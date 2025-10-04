import cv2
import numpy as np
import random
import math
import time
import mediapipe as mp
import pygame
from pygame import mixer
import os
from collections import deque

# Initialize pygame mixer with more sound channels
pygame.mixer.init(frequency=44100, size=-16, channels=4)
mixer.set_num_channels(8)

# Load sound effects
def load_sound(file):
    try:
        return mixer.Sound(file)
    except:
        print(f"Warning: Could not load sound {file}")
        return None

# Initialize empty sound lists
slice_sounds = []
explosion_sound = None
powerup_sound = None
combo_sounds = []

# Try to load sounds if they exist
if os.path.exists('sounds'):
    slice_sounds = [load_sound(f'sounds/slice_{i}.wav') for i in range(1, 4)]
    explosion_sound = load_sound('sounds/explosion.wav')
    powerup_sound = load_sound('sounds/powerup.wav')
    combo_sounds = [load_sound(f'sounds/combo_{i}.wav') for i in range(1, 4)]

# Initialize MediaPipe Hands with more configuration
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(
    max_num_hands=2,  # Support for two hands
    min_detection_confidence=0.8,
    min_tracking_confidence=0.7,
    model_complexity=1)

mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

# Game parameters
WIDTH, HEIGHT = 1024, 768  # Higher resolution
FPS = 60

# Fruit and object definitions
class GameObject:
    def __init__(self, obj_type, radius, color, points, speed_range, texture=None):
        self.type = obj_type
        self.radius = radius
        self.color = color
        self.points = points
        self.speed = random.uniform(*speed_range)
        self.x = random.randint(radius, WIDTH - radius)
        self.y = HEIGHT + radius
        self.angle = random.uniform(-0.8, 0.8)
        self.slices = []
        self.sliced = False
        self.texture = texture
        self.rotation = 0
        self.rotation_speed = random.uniform(-3, 3)
        self.scale = 1.0
        self.particles = []
        self.spawn_time = time.time()
        
    def point_to_line_distance(self, px, py, x1, y1, x2, y2):
        # Calculate the distance from point (px, py) to line segment (x1, y1) to (x2, y2)
        A = px - x1
        B = py - y1
        C = x2 - x1
        D = y2 - y1
        
        dot = A * C + B * D
        len_sq = C * C + D * D
        
        if len_sq == 0:
            return math.sqrt(A * A + B * B)
        
        param = dot / len_sq
        
        if param < 0:
            return math.sqrt(A * A + B * B)
        elif param > 1:
            return math.sqrt((px - x2) * (px - x2) + (py - y2) * (py - y2))
        
        return abs(A * D - C * B) / math.sqrt(len_sq)
        
    def update(self):
        if not self.sliced:
            self.x += self.angle * 2.5
            self.y -= self.speed
            self.rotation += self.rotation_speed
        else:
            for slice in self.slices:
                slice['x'] += slice['dx']
                slice['y'] += slice['dy']
                slice['rotation'] += slice['d_rotation']
                slice['scale'] *= 0.98  # Shrink over time
                
        # Update particles
        for p in self.particles[:]:
            p['x'] += p['dx']
            p['y'] += p['dy']
            p['life'] -= 1
            if p['life'] <= 0:
                self.particles.remove(p)
    
    def draw(self, frame):
        if not self.sliced and self.texture is not None:
            # Draw textured object
            size = int(self.radius * 2 * self.scale)
            if size > 0:
                resized_texture = cv2.resize(self.texture, (size, size))
                texture_mask = resized_texture[:, :, 3] / 255.0
                inv_mask = 1.0 - texture_mask
                
                y1 = int(self.y - self.radius * self.scale)
                y2 = y1 + size
                x1 = int(self.x - self.radius * self.scale)
                x2 = x1 + size
                
                if 0 <= y1 < HEIGHT and 0 <= y2 < HEIGHT and 0 <= x1 < WIDTH and 0 <= x2 < WIDTH:
                    for c in range(0, 3):
                        frame[y1:y2, x1:x2, c] = (
                            texture_mask * resized_texture[:, :, c] + 
                            inv_mask * frame[y1:y2, x1:x2, c])
        elif not self.sliced:
            # Fallback to circle if no texture
            cv2.circle(frame, (int(self.x), int(self.y)), int(self.radius * self.scale), 
                      self.color, -1)
        
        # Draw slices
        for slice in self.slices:
            if slice['texture'] is not None:
                size = int(self.radius * 2 * slice['scale'])
                if size > 0:
                    resized_texture = cv2.resize(slice['texture'], (size, size))
                    texture_mask = resized_texture[:, :, 3] / 255.0
                    inv_mask = 1.0 - texture_mask
                    
                    y1 = int(slice['y'] - self.radius * slice['scale'])
                    y2 = y1 + size
                    x1 = int(slice['x'] - self.radius * slice['scale'])
                    x2 = x1 + size
                    
                    if 0 <= y1 < HEIGHT and 0 <= y2 < HEIGHT and 0 <= x1 < WIDTH and 0 <= x2 < WIDTH:
                        for c in range(0, 3):
                            frame[y1:y2, x1:x2, c] = (
                                texture_mask * resized_texture[:, :, c] + 
                                inv_mask * frame[y1:y2, x1:x2, c])
        
        # Draw particles
        for p in self.particles:
            if p['life'] > 0:
                alpha = min(1.0, p['life'] / 30.0)
                color = [int(c * alpha) for c in p['color']]
                cv2.circle(frame, (int(p['x']), int(p['y'])), int(p['size']), color, -1)

class Fruit(GameObject):
    def __init__(self, obj_type, texture=None):
        super().__init__(
            obj_type=obj_type,
            radius=FRUIT_DATA[obj_type]['radius'],
            color=FRUIT_DATA[obj_type]['color'],
            points=FRUIT_DATA[obj_type]['points'],
            speed_range=FRUIT_DATA[obj_type]['speed_range'],
            texture=texture)
        
        # Special properties for fruits
        self.is_powerup = FRUIT_DATA[obj_type].get('powerup', False)
        self.combo_value = FRUIT_DATA[obj_type].get('combo_value', 1)
    
    def slice(self, x1, y1, x2, y2):
        distance = self.point_to_line_distance(self.x, self.y, x1, y1, x2, y2)
        if distance < self.radius and not self.sliced:
            self.sliced = True
            self.create_slices(x1, y1, x2, y2)
            self.create_particles()
            
            # Play random slice sound
            if slice_sounds:
                random.choice(slice_sounds).play()
            
            return self.points, self.combo_value, self.is_powerup
        return 0, 0, False
    
    def create_slices(self, x1, y1, x2, y2):
        # Calculate slice direction
        dx = x2 - x1
        dy = y2 - y1
        norm = math.sqrt(dx*dx + dy*dy)
        if norm > 0:
            dx /= norm
            dy /= norm
        
        # Create two slices flying in opposite directions
        slice_texture = None
        if self.texture is not None:
            h, w = self.texture.shape[:2]
            if dx > 0:  # Slice from left to right
                slice1 = self.texture[:, :w//2]
                slice2 = self.texture[:, w//2:]
            else:  # Slice from right to left
                slice1 = self.texture[:, w//2:]
                slice2 = self.texture[:, :w//2]
            
            slice_texture = [slice1, slice2]
        
        for i in range(2):
            self.slices.append({
                'x': self.x,
                'y': self.y,
                'dx': random.uniform(-3, -1) if i == 0 else random.uniform(1, 3),
                'dy': random.uniform(-5, -2),
                'rotation': 0,
                'd_rotation': random.uniform(-10, 10),
                'scale': 1.0,
                'texture': slice_texture[i] if slice_texture else None
            })
    
    def create_particles(self):
        # Create juice particles
        for _ in range(20):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(1, 5)
            self.particles.append({
                'x': self.x,
                'y': self.y,
                'dx': math.cos(angle) * speed,
                'dy': math.sin(angle) * speed,
                'size': random.randint(2, 5),
                'color': self.color,
                'life': random.randint(20, 40)
            })

class Bomb(GameObject):
    def __init__(self, texture=None):
        super().__init__(
            obj_type='bomb',
            radius=35,
            color=(50, 50, 50),
            points=-10,  # Negative points for hitting
            speed_range=(4, 6),
            texture=texture)
        
        self.fuse_time = random.uniform(3, 5)  # Time until explosion
        self.exploded = False
    
    def update(self):
        super().update()
        
        # Check for explosion
        if not self.sliced and not self.exploded:
            if time.time() - self.spawn_time > self.fuse_time:
                self.explode()
    
    def slice(self, x1, y1, x2, y2):
        distance = self.point_to_line_distance(self.x, self.y, x1, y1, x2, y2)
        if distance < self.radius and not self.sliced and not self.exploded:
            self.explode()
            return self.points, 0, False
        return 0, 0, False
    
    def explode(self):
        self.exploded = True
        self.create_explosion_particles()
        if explosion_sound:
            explosion_sound.play()
    
    def create_explosion_particles(self):
        # Create explosion particles
        for _ in range(50):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(2, 10)
            self.particles.append({
                'x': self.x,
                'y': self.y,
                'dx': math.cos(angle) * speed,
                'dy': math.sin(angle) * speed,
                'size': random.randint(3, 8),
                'color': (random.randint(200, 255), random.randint(50, 150), 0),
                'life': random.randint(30, 60)
            })

# Load textures
def load_texture(file, size):
    if not os.path.exists(file):
        return None
    img = cv2.imread(file, cv2.IMREAD_UNCHANGED)
    if img is not None:
        img = cv2.resize(img, (size, size))
    return img

# Game data configuration
FRUIT_DATA = {
    'apple': {
        'radius': 35,
        'color': (50, 80, 220),
        'points': 10,
        'speed_range': (4, 7),
        'texture': 'textures/apple.png',
        'combo_value': 1
    },
    'banana': {
        'radius': 40,
        'color': (20, 220, 220),
        'points': 15,
        'speed_range': (5, 8),
        'texture': 'textures/banana.png',
        'combo_value': 2
    },
    'orange': {
        'radius': 30,
        'color': (0, 165, 255),
        'points': 5,
        'speed_range': (3, 6),
        'texture': 'textures/orange.png',
        'combo_value': 1
    },
    'watermelon': {
        'radius': 45,
        'color': (60, 180, 60),
        'points': 20,
        'speed_range': (3, 5),
        'texture': 'textures/watermelon.png',
        'combo_value': 3
    },
    'golden': {
        'radius': 30,
        'color': (0, 215, 255),
        'points': 50,
        'speed_range': (7, 9),
        'texture': 'textures/golden.png',
        'combo_value': 5,
        'powerup': True,
        'spawn_chance': 0.05
    },
    'bomb': {
        'radius': 35,
        'color': (50, 50, 50),
        'points': -10,
        'speed_range': (4, 6),
        'texture': 'textures/bomb.png',
        'spawn_chance': 0.15
    }
}

# Load all textures
for obj in FRUIT_DATA.values():
    if 'texture' in obj:
        obj['texture'] = load_texture(obj['texture'], obj['radius'] * 2)

class Game:
    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        
        # Game state
        self.objects = []
        self.score = 0
        self.high_score = 0
        self.last_spawn_time = time.time()
        self.game_over = False
        self.game_started = False
        self.start_time = time.time()
        self.game_duration = 60  # 60 seconds game
        self.combo = 0
        self.combo_multiplier = 1
        self.last_slice_time = 0
        self.combo_timeout = 1.0  # Seconds to maintain combo
        self.special_move_available = True
        self.special_move_cooldown = 0
        self.special_move_duration = 0
        
        # Gesture recognition
        self.gestures = {
            'fist': False,
            'open_hand': False,
            'peace_sign': False,
            'pointing': False
        }
        self.prev_gestures = self.gestures.copy()
        
        # Load high score
        self.load_high_score()
    
    def load_high_score(self):
        try:
            with open('highscore.dat', 'r') as f:
                self.high_score = int(f.read())
        except:
            self.high_score = 0
    
    def save_high_score(self):
        with open('highscore.dat', 'w') as f:
            f.write(str(self.high_score))
    
    def process_frame(self, frame):
        frame = cv2.flip(frame, 1)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Process hand landmarks
        results = hands.process(rgb_frame)
        hand_landmarks_list = []
        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                mp_drawing.draw_landmarks(
                    frame,
                    hand_landmarks,
                    mp_hands.HAND_CONNECTIONS,
                    mp_drawing_styles.get_default_hand_landmarks_style(),
                    mp_drawing_styles.get_default_hand_connections_style())
                hand_landmarks_list.append(hand_landmarks)
        
        return frame, hand_landmarks_list
    
    def detect_gestures(self, hand_landmarks_list):
        self.prev_gestures = self.gestures.copy()
        self.gestures = {
            'fist': False,
            'open_hand': False,
            'peace_sign': False,
            'pointing': False
        }
        
        for hand_landmarks in hand_landmarks_list:
            # Get key points
            tips = [
                hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_TIP],
                hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP],
                hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_TIP],
                hand_landmarks.landmark[mp_hands.HandLandmark.RING_FINGER_TIP],
                hand_landmarks.landmark[mp_hands.HandLandmark.PINKY_TIP]
            ]
            
            mcp_joints = [  # Metacarpophalangeal joints (base of fingers)
                hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_MCP],
                hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_MCP],
                hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_MCP],
                hand_landmarks.landmark[mp_hands.HandLandmark.RING_FINGER_MCP],
                hand_landmarks.landmark[mp_hands.HandLandmark.PINKY_MCP]
            ]
            
            # Calculate distances from tips to palm base (for normalization)
            palm_base = hand_landmarks.landmark[mp_hands.HandLandmark.WRIST]
            ref_dist = math.sqrt(
                (tips[0].x - palm_base.x)**2 + 
                (tips[0].y - palm_base.y)**2)
            
            # Check for each gesture
            fingers_extended = 0
            for i in range(1, 5):  # Skip thumb
                tip = tips[i]
                mcp = mcp_joints[i]
                pip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_PIP]
                
                # Check if finger is extended (tip is above PIP joint)
                if tip.y < pip.y:
                    fingers_extended += 1
            
            # Thumb extended check (different from other fingers)
            thumb_tip = tips[0]
            thumb_ip = hand_landmarks.landmark[mp_hands.HandLandmark.THUMB_IP]
            thumb_extended = thumb_tip.x > thumb_ip.x
            
            # Determine gestures
            if fingers_extended == 0:
                self.gestures['fist'] = True
            elif fingers_extended == 5:
                self.gestures['open_hand'] = True
            elif fingers_extended == 2 and not thumb_extended:
                # Check if it's peace sign (index and middle extended)
                index_tip = tips[1]
                middle_tip = tips[2]
                ring_tip = tips[3]
                
                if (index_tip.y < middle_tip.y and 
                    middle_tip.y < ring_tip.y and 
                    abs(index_tip.x - middle_tip.x) < 0.1 * ref_dist):
                    self.gestures['peace_sign'] = True
            elif fingers_extended == 1 and thumb_extended:
                self.gestures['pointing'] = True
    
    def spawn_object(self):
        current_time = time.time()
        if current_time - self.last_spawn_time > 0.3:  # Spawn every 0.3 seconds
            # Determine what to spawn based on probabilities
            spawn_choices = []
            for obj_type, data in FRUIT_DATA.items():
                if obj_type == 'bomb':
                    # Reduce bomb frequency when in special move
                    if self.special_move_duration > 0:
                        spawn_chance = data.get('spawn_chance', 0.15) * 0.2
                    else:
                        spawn_chance = data.get('spawn_chance', 0.15)
                else:
                    spawn_chance = data.get('spawn_chance', 1.0)
                
                if random.random() < spawn_chance:
                    spawn_choices.append(obj_type)
            
            if spawn_choices:
                obj_type = random.choice(spawn_choices)
                if obj_type == 'bomb':
                    self.objects.append(Bomb(FRUIT_DATA[obj_type].get('texture')))
                else:
                    self.objects.append(Fruit(obj_type, FRUIT_DATA[obj_type].get('texture')))
                self.last_spawn_time = current_time
    
    def update_combo(self, points_added):
        current_time = time.time()
        
        if points_added > 0:
            self.combo += 1
            self.last_slice_time = current_time
            
            # Increase multiplier based on combo count
            if self.combo >= 15:
                self.combo_multiplier = 4
            elif self.combo >= 10:
                self.combo_multiplier = 3
            elif self.combo >= 5:
                self.combo_multiplier = 2
            else:
                self.combo_multiplier = 1
            
            # Play combo sound at thresholds
            if combo_sounds:
                if self.combo == 5:
                    combo_sounds[0].play()
                elif self.combo == 10:
                    combo_sounds[1].play()
                elif self.combo == 15:
                    combo_sounds[2].play()
        else:
            # Reset combo if too much time passed or hit a bomb
            if current_time - self.last_slice_time > self.combo_timeout or points_added < 0:
                self.combo = 0
                self.combo_multiplier = 1
    
    def activate_special_move(self):
        if self.special_move_available:
            self.special_move_duration = 5.0  # 5 seconds
            self.special_move_available = False
            self.special_move_cooldown = 15.0  # 15 second cooldown
            if powerup_sound:
                powerup_sound.play()
    
    def update_special_move(self, delta_time):
        if self.special_move_duration > 0:
            self.special_move_duration = max(0, self.special_move_duration - delta_time)
        
        if self.special_move_cooldown > 0 and self.special_move_duration <= 0:
            self.special_move_cooldown = max(0, self.special_move_cooldown - delta_time)
        elif self.special_move_cooldown <= 0:
            self.special_move_available = True
    
    def update(self, hand_landmarks_list, delta_time):
        if not self.game_started or self.game_over:
            return
        
        # Update special move
        self.update_special_move(delta_time)
        
        # Check for special move activation (open hand gesture)
        if (self.gestures['open_hand'] and not self.prev_gestures['open_hand'] and 
            self.special_move_available):
            self.activate_special_move()
        
        # Spawn objects
        self.spawn_object()
        
        # Update objects
        for obj in self.objects[:]:
            obj.update()
            
            # Remove objects that are out of screen
            if (obj.y < -obj.radius * 2 or 
                (isinstance(obj, Bomb) and obj.exploded and len(obj.particles) == 0) or
                (obj.sliced and all(s['y'] < -obj.radius * 2 for s in obj.slices))):
                self.objects.remove(obj)
        
        # Check for slices with hand landmarks
        if self.gestures['peace_sign'] or self.gestures['pointing']:
            for hand_landmarks in hand_landmarks_list:
                # Get index and middle finger positions for slicing
                index_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]
                middle_tip = hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_TIP]
                
                # Convert normalized coordinates to screen coordinates
                ix, iy = int(index_tip.x * WIDTH), int(index_tip.y * HEIGHT)
                mx, my = int(middle_tip.x * WIDTH), int(middle_tip.y * HEIGHT)
                
                # Check for object slices
                for obj in self.objects:
                    points, combo_value, is_powerup = obj.slice(ix, iy, mx, my)
                    if points != 0:
                        actual_points = points * self.combo_multiplier
                        self.score += actual_points
                        self.update_combo(combo_value)
                        
                        if is_powerup:
                            self.special_move_available = True
                            self.special_move_cooldown = 0
    
    def draw(self, frame):
        # Draw game objects
        for obj in self.objects:
            obj.draw(frame)
        
        # Draw score and game info
        cv2.putText(frame, f"Score: {self.score}", (20, 40), 
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        
        # Draw combo info
        if self.combo > 0:
            combo_text = f"Combo: {self.combo}x{self.combo_multiplier}!"
            text_size = cv2.getTextSize(combo_text, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)[0]
            cv2.putText(frame, combo_text, (WIDTH - text_size[0] - 20, 40), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
        
        # Draw time remaining
        if self.game_started and not self.game_over:
            time_left = max(0, self.game_duration - (time.time() - self.start_time))
            cv2.putText(frame, f"Time: {int(time_left)}s", (WIDTH // 2 - 50, 40), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        
        # Draw special move status
        if self.special_move_duration > 0:
            cv2.putText(frame, "SPECIAL MOVE ACTIVE!", (WIDTH // 2 - 150, 80), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
        elif not self.special_move_available:
            cooldown = int(self.special_move_cooldown)
            cv2.putText(frame, f"Special Move: {cooldown}s", (20, 80), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
        else:
            cv2.putText(frame, "Special Move: READY (Open Hand)", (20, 80), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Draw start screen
        if not self.game_started:
            overlay = np.zeros_like(frame, dtype=np.uint8)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            cv2.putText(frame, "GESTURE FRUIT NINJA", (WIDTH // 2 - 250, HEIGHT // 2 - 100), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 3)
            cv2.putText(frame, "High Score: " + str(self.high_score), (WIDTH // 2 - 100, HEIGHT // 2 - 40), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            cv2.putText(frame, "Make a Peace Sign to Slice", (WIDTH // 2 - 200, HEIGHT // 2 + 20), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 255), 2)
            cv2.putText(frame, "Open Hand for Special Move", (WIDTH // 2 - 200, HEIGHT // 2 + 60), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 255), 2)
            cv2.putText(frame, "Press SPACE to Start", (WIDTH // 2 - 150, HEIGHT // 2 + 120), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        
        # Draw game over screen
        if self.game_over:
            overlay = np.zeros_like(frame, dtype=np.uint8)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            cv2.putText(frame, "GAME OVER", (WIDTH // 2 - 150, HEIGHT // 2 - 80), 
                       cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 3)
            cv2.putText(frame, f"Final Score: {self.score}", (WIDTH // 2 - 150, HEIGHT // 2 - 20), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 2)
            
            if self.score > self.high_score:
                cv2.putText(frame, "NEW HIGH SCORE!", (WIDTH // 2 - 150, HEIGHT // 2 + 30), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                self.high_score = self.score
                self.save_high_score()
            
            cv2.putText(frame, "Press R to Restart", (WIDTH // 2 - 150, HEIGHT // 2 + 80), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 255), 2)
            cv2.putText(frame, "Press Q to Quit", (WIDTH // 2 - 120, HEIGHT // 2 + 120), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 255), 2)
    
    def reset_game(self):
        self.objects = []
        self.score = 0
        self.game_over = False
        self.game_started = True
        self.start_time = time.time()
        self.combo = 0
        self.combo_multiplier = 1
        self.last_slice_time = 0
        self.special_move_available = True
        self.special_move_cooldown = 0
        self.special_move_duration = 0
    
    def run(self):
        prev_time = time.time()
        
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            
            # Calculate delta time
            current_time = time.time()
            delta_time = current_time - prev_time
            prev_time = current_time
            
            # Process frame and get hand landmarks
            frame, hand_landmarks_list = self.process_frame(frame)
            
            # Detect gestures
            if hand_landmarks_list:
                self.detect_gestures(hand_landmarks_list)
            
            # Update game state
            if self.game_started and not self.game_over:
                # Check game time
                if time.time() - self.start_time > self.game_duration:
                    self.game_over = True
                else:
                    self.update(hand_landmarks_list, delta_time)
            
            # Draw game
            self.draw(frame)
            
            # Display frame
            cv2.imshow('Advanced Gesture Controlled Game', frame)
            
            # Handle input
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('r') and (self.game_over or not self.game_started):
                self.reset_game()
            elif key == 32 and not self.game_started:  # Space bar
                self.reset_game()
        
        self.cap.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    game = Game()
    game.run()