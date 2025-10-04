import cv2
import numpy as np
import random
import math
import time
import mediapipe as mp

# Initialize MediaPipe Hands
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(
    max_num_hands=1,
    min_detection_confidence=0.7,
    min_tracking_confidence=0.5)
mp_drawing = mp.solutions.drawing_utils

# Game parameters
WIDTH, HEIGHT = 800, 600
FPS = 60
GAME_MODES = ['classic', 'arcade', 'zen']
FRUIT_TYPES = ['apple', 'banana', 'orange', 'watermelon', 'special_star', 'special_rainbow']
FRUIT_COLORS = {
    'apple': (50, 80, 220),
    'banana': (20, 220, 220),
    'orange': (0, 165, 255),
    'watermelon': (60, 180, 60),
    'special_star': (255, 215, 0),
    'special_rainbow': (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)),
    'bomb': (50, 50, 50)
}
FRUIT_RADII = {
    'apple': 30,
    'banana': 35,
    'orange': 25,
    'watermelon': 40,
    'special_star': 45,
    'special_rainbow': 50,
    'bomb': 35
}
FRUIT_POINTS = {
    'apple': 10,
    'banana': 15,
    'orange': 5,
    'watermelon': 20,
    'special_star': 50,
    'special_rainbow': 100,
    'bomb': -50
}

class Particle:
    def __init__(self, x, y, color):
        self.x = x
        self.y = y
        self.color = color
        self.size = random.randint(2, 6)
        angle = random.uniform(0, 2 * math.pi)
        speed = random.uniform(2, 8)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.lifetime = 30
    
    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += 0.2  # gravity
        self.lifetime -= 1
        self.size = max(0, self.size - 0.1)
    
    def draw(self, frame):
        alpha = self.lifetime / 30
        color = tuple(int(c * alpha) for c in self.color)
        cv2.circle(frame, (int(self.x), int(self.y)), int(self.size), color, -1)

class Fruit:
    def __init__(self, game_mode='classic', difficulty=1.0):
        self.type = 'bomb' if random.random() < 0.1 * difficulty else random.choice(FRUIT_TYPES[:-2])
        if random.random() < 0.05 * difficulty:  # 5% chance for special fruits, increases with difficulty
            self.type = random.choice(FRUIT_TYPES[-2:])
        
        self.radius = FRUIT_RADII[self.type]
        self.color = FRUIT_COLORS[self.type]
        self.points = FRUIT_POINTS[self.type]
        self.x = random.randint(self.radius, WIDTH - self.radius)
        self.y = HEIGHT + self.radius
        
        # Adjust speed based on game mode and difficulty
        base_speed = 3 if game_mode == 'zen' else 5
        self.speed = random.uniform(base_speed, base_speed + 4) * difficulty
        self.angle = random.uniform(-0.5, 0.5) * difficulty
        
        self.slices = []
        self.particles = []
        self.sliced = False
        self.special_effect = None
        
        if self.type == 'special_star':
            self.special_effect = 'double_points'
        elif self.type == 'special_rainbow':
            self.special_effect = 'slow_motion'
    
    def update(self):
        if not self.sliced:
            self.x += self.angle * 2
            self.y -= self.speed
            if self.type == 'special_rainbow':
                self.color = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
        else:
            for slice in self.slices:
                slice[0] += slice[2]
                slice[1] += slice[3]
                slice[3] += 0.2  # gravity
        
        # Update particles
        for particle in self.particles[:]:
            particle.update()
            if particle.lifetime <= 0:
                self.particles.remove(particle)
    
    def draw(self, frame):
        if not self.sliced:
            if self.type == 'bomb':
                # Draw bomb
                cv2.circle(frame, (int(self.x), int(self.y)), self.radius, self.color, -1)
                cv2.circle(frame, (int(self.x), int(self.y - self.radius * 0.7)), 
                          int(self.radius * 0.2), (50, 50, 50), -1)  # fuse
            elif self.type == 'special_star':
                # Draw star shape
                points = []
                for i in range(5):
                    angle = i * 4 * math.pi / 5
                    points.append((
                        int(self.x + self.radius * math.cos(angle)),
                        int(self.y + self.radius * math.sin(angle))
                    ))
                points = np.array(points, np.int32)
                cv2.fillPoly(frame, [points], self.color)
            else:
                # Draw regular fruit
                cv2.circle(frame, (int(self.x), int(self.y)), self.radius, self.color, -1)
                # Draw highlight
                cv2.circle(frame, (int(self.x - self.radius/3), int(self.y - self.radius/3)), 
                          int(self.radius/4), (255, 255, 255), -1)
        else:
            for slice in self.slices:
                cv2.circle(frame, (int(slice[0]), int(slice[1])), self.radius//2, self.color, -1)
        
        # Draw particles
        for particle in self.particles:
            particle.draw(frame)
    
    def slice(self, x1, y1, x2, y2):
        if self.sliced:
            return 0, None
        
        distance = self.point_to_line_distance(self.x, self.y, x1, y1, x2, y2)
        if distance < self.radius:
            self.sliced = True
            
            # Create slices
            self.slices = [
                [self.x, self.y, random.uniform(-3, -1), random.uniform(-5, -2)],
                [self.x, self.y, random.uniform(1, 3), random.uniform(-5, -2)]
            ]
            
            # Create particles
            for _ in range(20):
                self.particles.append(Particle(self.x, self.y, self.color))
            
            return self.points, self.special_effect
        return 0, None
    
    def point_to_line_distance(self, px, py, x1, y1, x2, y2):
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0 and dy == 0:
            return math.sqrt((px - x1)**2 + (py - y1)**2)
        lx = px - x1
        ly = py - y1
        proj = (lx * dx + ly * dy) / (dx * dx + dy * dy)
        proj = max(0, min(1, proj))
        nx = x1 + proj * dx
        ny = y1 + proj * dy
        return math.sqrt((px - nx)**2 + (py - ny)**2)

class Game:
    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        self.reset_game()
    
    def reset_game(self):
        self.fruits = []
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.last_fruit_time = time.time()
        self.game_over = False
        self.start_time = time.time()
        self.game_mode = 'classic'
        self.difficulty = 1.0
        self.special_effects = {
            'double_points': 0,  # timer for double points
            'slow_motion': 0     # timer for slow motion
        }
        self.game_duration = {
            'classic': 60,
            'arcade': 90,
            'zen': float('inf')
        }[self.game_mode]
        self.blade_trail = []  # store points for blade trail effect
    
    def process_frame(self, frame):
        frame = cv2.flip(frame, 1)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        results = hands.process(rgb_frame)
        hand_landmarks = None
        if results.multi_hand_landmarks:
            hand_landmarks = results.multi_hand_landmarks[0]
            mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
        
        return frame, hand_landmarks
    
    def update(self, hand_landmarks, frame):
        current_time = time.time()
        
        # Update difficulty in arcade mode
        if self.game_mode == 'arcade':
            self.difficulty = 1.0 + (current_time - self.start_time) / 30  # increase difficulty every 30 seconds
        
        # Check game time
        if current_time - self.start_time > self.game_duration and self.game_duration != float('inf'):
            self.game_over = True
            return
        
        # Update special effects timers
        for effect in self.special_effects:
            if self.special_effects[effect] > 0:
                self.special_effects[effect] -= 1
        
        # Spawn new fruits
        spawn_interval = 0.7 if self.special_effects['slow_motion'] > 0 else 0.5
        if current_time - self.last_fruit_time > spawn_interval:
            if random.random() < 0.7 * self.difficulty:
                self.fruits.append(Fruit(self.game_mode, self.difficulty))
                self.last_fruit_time = current_time
        
        # Update fruits
        for fruit in self.fruits[:]:
            if self.special_effects['slow_motion'] > 0:
                fruit.speed *= 0.5
            fruit.update()
            if (fruit.y < -fruit.radius or 
                (fruit.sliced and all(s[1] < -fruit.radius for s in fruit.slices))):
                self.fruits.remove(fruit)
                if not fruit.sliced and fruit.type != 'bomb':
                    self.combo = 0  # reset combo if fruit is missed
        
        # Handle hand tracking and slicing
        if hand_landmarks:
            index_tip = hand_landmarks.landmark[mp_hands.HandLandmark.INDEX_FINGER_TIP]
            middle_tip = hand_landmarks.landmark[mp_hands.HandLandmark.MIDDLE_FINGER_TIP]
            
            ix, iy = int(index_tip.x * WIDTH), int(index_tip.y * HEIGHT)
            mx, my = int(middle_tip.x * WIDTH), int(middle_tip.y * HEIGHT)
            
            # Update blade trail
            self.blade_trail.append(((ix + mx)//2, (iy + my)//2))
            if len(self.blade_trail) > 10:
                self.blade_trail.pop(0)
            
            # Draw blade trail
            if len(self.blade_trail) > 1:
                for i in range(len(self.blade_trail) - 1):
                    p1 = self.blade_trail[i]
                    p2 = self.blade_trail[i + 1]
                    alpha = (i + 1) / len(self.blade_trail)
                    color = (int(255 * alpha), int(255 * alpha), 255)
                    cv2.line(frame, p1, p2, color, 2)
            
            # Check for fruit slices
            for fruit in self.fruits:
                points, effect = fruit.slice(ix, iy, mx, my)
                if points != 0:
                    self.combo += 1
                    self.max_combo = max(self.max_combo, self.combo)
                    
                    # Apply combo multiplier
                    if self.combo > 1:
                        points *= (1 + self.combo * 0.1)  # 10% bonus per combo
                    
                    # Apply double points effect
                    if self.special_effects['double_points'] > 0:
                        points *= 2
                    
                    self.score += int(points)
                    
                    # Apply special effects
                    if effect == 'double_points':
                        self.special_effects['double_points'] = 300  # 5 seconds
                    elif effect == 'slow_motion':
                        self.special_effects['slow_motion'] = 180   # 3 seconds
    
    def draw(self, frame):
        # Draw fruits
        for fruit in self.fruits:
            fruit.draw(frame)
        
        # Draw HUD
        cv2.putText(frame, f"Score: {int(self.score)}", (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        
        if self.game_mode != 'zen':
            time_left = max(0, self.game_duration - (time.time() - self.start_time))
            cv2.putText(frame, f"Time: {int(time_left)}s", (WIDTH - 150, 30), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        
        # Draw combo
        if self.combo > 1:
            cv2.putText(frame, f"Combo: x{self.combo}", (WIDTH//2 - 70, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 2)
        
        # Draw active effects
        y_offset = 60
        if self.special_effects['double_points'] > 0:
            cv2.putText(frame, "2X POINTS!", (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 215, 0), 2)
            y_offset += 30
        if self.special_effects['slow_motion'] > 0:
            cv2.putText(frame, "SLOW MOTION", (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        
        # Draw game over screen
        if self.game_over:
            overlay = np.zeros_like(frame, dtype=np.uint8)
            cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
            
            cv2.putText(frame, "GAME OVER", (WIDTH//2 - 150, HEIGHT//2 - 70), 
                       cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
            cv2.putText(frame, f"Final Score: {int(self.score)}", (WIDTH//2 - 150, HEIGHT//2), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            cv2.putText(frame, f"Max Combo: x{self.max_combo}", (WIDTH//2 - 150, HEIGHT//2 + 50), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 2)
            
            # Draw mode selection
            y_offset = HEIGHT//2 + 100
            for i, mode in enumerate(GAME_MODES):
                color = (0, 255, 0) if mode == self.game_mode else (255, 255, 255)
                cv2.putText(frame, f"Press {i+1} for {mode.title()} Mode", 
                           (WIDTH//2 - 150, y_offset + i*40),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            
            cv2.putText(frame, "Press SPACE to start", (WIDTH//2 - 150, y_offset + 120),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    def run(self):
        prev_time = time.time()
        
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            
            frame, hand_landmarks = self.process_frame(frame)
            
            if not self.game_over:
                self.update(hand_landmarks, frame)
            
            self.draw(frame)
            
            cv2.imshow('Gesture Controlled Fruit Ninja', frame)
            
            # Handle input
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif self.game_over:
                if key == ord('1'):
                    self.game_mode = 'classic'
                elif key == ord('2'):
                    self.game_mode = 'arcade'
                elif key == ord('3'):
                    self.game_mode = 'zen'
                elif key == ord(' '):
                    self.reset_game()
            
            # Control frame rate
            current_time = time.time()
            delay = max(1, int(1000/FPS - (current_time - prev_time)*1000))
            prev_time = current_time
        
        self.cap.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    game = Game()
    game.run()