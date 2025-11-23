"""
Rododio's Bouncy Adventure
A simple side-scrolling parkour game for a 6-year-old named Rododio.

Requirements satisfied:
- Python 3 + Pygame
- All graphics drawn with shapes (no external image files)
- Single control: SPACEBAR to jump
- Start screen, main game, game-over screen
- Smooth 60 FPS animation, gradual speed increase
- Simple programmatic sounds for jump, collect, crash (fallback if needed)
- Well-commented, self-contained code
"""

import pygame
import random
import math
import struct
import sys
import json
import os
from array import array
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

# ---------------------------
# Basic configuration
# ---------------------------
SCREEN_WIDTH = 900
SCREEN_HEIGHT = 450
FPS = 60

GROUND_Y = SCREEN_HEIGHT - 80  # y coordinate of the ground line
PLAYER_WIDTH = 48
PLAYER_HEIGHT = 64

# Colors
SKY_COLOR = (173, 216, 230)      # soft blue
GROUND_COLOR = (120, 200, 120)   # soft green
TEXT_COLOR = (20, 20, 30)
Rododio_COLOR = (255, 200, 90)
Rododio_JUMP_COLOR = (255, 230, 140)
OBSTACLE_COLOR = (100, 170, 90)
STAR_COLOR = (255, 215, 0)

# Speed progression
INITIAL_SCROLL_SPEED = 4.0
MAX_SCROLL_SPEED = 10.0
SPEED_INCREASE_RATE = 0.002  # per frame, small gentle increase

# Reward and obstacle spawn parameters
OBSTACLE_SPAWN_DELAY = 120  # frames at start (~2 seconds)
OBSTACLE_MIN_GAP = 300
OBSTACLE_MAX_GAP = 650

STAR_SPAWN_CHANCE = 0.02  # chance per frame to spawn a star (small)
POWERUP_SPAWN_CHANCE = 0.001  # chance per frame to spawn a flying power-up
FLY_POWERUP_DURATION = 3.0  # seconds of flying
FLY_SCORE_PER_SECOND = 6  # points per second while flying

# Jump physics
GRAVITY = 0.9
JUMP_VELOCITY = -18

# Sound params
SAMPLE_RATE = 44100
SAMPLE_WIDTH = 2  # bytes per sample (16-bit)
CHANNELS = 1

# Initialize pygame
pygame.init()
pygame.mixer.pre_init(SAMPLE_RATE, -16, CHANNELS, 512)
pygame.mixer.init()
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("Rododio's Bouncy Adventure")
clock = pygame.time.Clock()
font_big = pygame.font.SysFont("arial", 48)
font_med = pygame.font.SysFont("arial", 28)
font_small = pygame.font.SysFont("arial", 18)

# ---------------------------
# Helper: programmatically create simple tones as pygame Sounds
# ---------------------------
def make_tone(freq_hz: float, duration_s: float = 0.15, volume: float = 0.5) -> pygame.mixer.Sound:
    """
    Create a simple sine wave sound and return a pygame Sound object.
    We build raw 16-bit PCM little-endian samples and pass as a bytes buffer to pygame.
    If the environment doesn't support creating sound from buffer, we catch the error
    and return a silent Sound fallback.
    """
    n_samples = int(SAMPLE_RATE * duration_s)
    max_amp = int(32767 * max(0.0, min(volume, 1.0)))
    samples = array('h')  # signed 16-bit
    for i in range(n_samples):
        t = i / SAMPLE_RATE
        # Add slight envelope for a nicer sound
        envelope = 1.0
        # quick fade out after first half
        if t > duration_s * 0.6:
            envelope = max(0.0, (duration_s - t) / (duration_s * 0.4))
        value = int(max_amp * envelope * math.sin(2.0 * math.pi * freq_hz * t))
        samples.append(value)
    try:
        snd = pygame.mixer.Sound(buffer=samples.tobytes())
        return snd
    except Exception:
        # Fallback: create an empty (silent) sound to avoid crashes
        empty = pygame.mixer.Sound(buffer=b'\x00' * n_samples * SAMPLE_WIDTH)
        return empty

# Create sounds for jump, collect, crash (distinct pitch/length)
jump_sound = make_tone(650, 0.12, 0.5)
collect_sound = make_tone(1050, 0.10, 0.6)
crash_sound = make_tone(220, 0.35, 0.6)

# ---------------------------
# Day/Night Cycle System
# ---------------------------

class DayNightCycle:
    """Manages the day/night color cycle"""
    
    def __init__(self, cycle_duration_frames: int):
        self.cycle_duration = cycle_duration_frames
        self.frame = 0
        self.day_colors = {
            "sky_top": (135, 206, 235),
            "sky_bottom": (210, 235, 255),
            "ground": (120, 200, 120),
            "mountain": (200, 220, 240),
            "tree": (150, 200, 150),
            "grass": (100, 180, 100),
        }
        self.night_colors = {
            "sky_top": (10, 20, 40),
            "sky_bottom": (40, 60, 80),
            "ground": (50, 80, 50),
            "mountain": (100, 110, 120),
            "tree": (80, 110, 80),
            "grass": (70, 130, 70),
        }
    
    def update(self):
        """Advance the cycle"""
        self.frame = (self.frame + 1) % self.cycle_duration
    
    def get_color(self, name: str) -> Tuple[int, int, int]:
        """Get the interpolated color for a given element"""
        # Calculate cycle progress (0 -> 1 -> 0)
        progress = abs(self.frame - self.cycle_duration / 2) / (self.cycle_duration / 2)
        # Invert so 1 is day and 0 is night
        progress = 1.0 - progress
        
        start_color = self.night_colors[name]
        end_color = self.day_colors[name]
        
        r = int(start_color[0] + (end_color[0] - start_color[0]) * progress)
        g = int(start_color[1] + (end_color[1] - start_color[1]) * progress)
        b = int(start_color[2] + (end_color[2] - start_color[2]) * progress)
        
        return (r, g, b)

# ---------------------------
# Enhanced Graphics System
# ---------------------------

@dataclass
class Particle:
    """Individual particle for visual effects"""
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: Tuple[int, int, int]
    particle_type: str = "default"

class ParticleSystem:
    """Manages particle effects for jumps, collections, and collisions"""
    
    def __init__(self):
        self.particles: List[Particle] = []
    
    def create_jump_particles(self, x: float, y: float):
        """Create particles when player jumps"""
        for _ in range(8):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(1, 3)
            self.particles.append(Particle(
                x=x + random.uniform(-10, 10),
                y=y + random.uniform(-5, 5),
                vx=math.cos(angle) * speed,
                vy=math.sin(angle) * speed - 2,
                life=1.0,
                max_life=1.0,
                size=random.uniform(2, 4),
                color=(255, 230, 140),
                particle_type="jump"
            ))
    
    def create_collect_particles(self, x: float, y: float):
        """Create sparkle particles when collecting stars"""
        for _ in range(12):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(2, 5)
            self.particles.append(Particle(
                x=x,
                y=y,
                vx=math.cos(angle) * speed,
                vy=math.sin(angle) * speed,
                life=1.0,
                max_life=1.0,
                size=random.uniform(3, 6),
                color=(255, 215, 0),
                particle_type="collect"
            ))
    
    def create_collision_particles(self, x: float, y: float):
        """Create impact particles when hitting obstacles"""
        for _ in range(15):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(1, 4)
            self.particles.append(Particle(
                x=x + random.uniform(-20, 20),
                y=y + random.uniform(-20, 20),
                vx=math.cos(angle) * speed,
                vy=math.sin(angle) * speed,
                life=1.0,
                max_life=1.0,
                size=random.uniform(2, 5),
                color=(200, 100, 100),
                particle_type="collision"
            ))
    
    def update(self):
        """Update all particles"""
        particles_to_remove = []
        for particle in self.particles:
            particle.x += particle.vx
            particle.y += particle.vy
            particle.vy += 0.2  # gravity
            particle.life -= 0.02
            
            if particle.life <= 0:
                particles_to_remove.append(particle)
        
        for particle in particles_to_remove:
            self.particles.remove(particle)
    
    def draw(self, surface):
        """Draw all particles"""
        for particle in self.particles:
            alpha = particle.life / particle.max_life
            size = particle.size * alpha
            
            if particle.particle_type == "collect":
                # Draw sparkles for collect particles
                points = []
                for i in range(4):
                    angle = i * math.pi / 2 + pygame.time.get_ticks() * 0.01
                    px = particle.x + math.cos(angle) * size
                    py = particle.y + math.sin(angle) * size
                    points.append((px, py))
                if len(points) >= 3:
                    color = tuple(int(c * alpha) for c in particle.color)
                    pygame.draw.polygon(surface, color, points, 1)
            else:
                # Draw circles for other particles
                color = tuple(int(c * alpha) for c in particle.color)
                pygame.draw.circle(surface, color, (int(particle.x), int(particle.y)), int(size))

class BackgroundLayer:
    """Parallax background layer for depth"""
    
    def __init__(self, color_name: str, elements: List[Dict], speed_factor: float):
        self.color_name = color_name
        self.elements = elements
        self.speed_factor = speed_factor
        self.time_offset = random.uniform(0, 1000)
    
    def update(self, scroll_speed: float):
        """Update background element positions"""
        for element in self.elements:
            element['x'] -= scroll_speed * self.speed_factor
            # Wrap around when element goes off screen
            if element['x'] < -element['width']:
                element['x'] = SCREEN_WIDTH + random.uniform(0, 200)
    
    def draw(self, surface, cycle: DayNightCycle):
        """Draw background elements"""
        layer_color = cycle.get_color(self.color_name)
        for element in self.elements:
            if element['type'] == 'mountain':
                # Draw simple mountain triangles
                points = [
                    (element['x'], element['y']),
                    (element['x'] + element['width'] // 2, element['y'] - element['height']),
                    (element['x'] + element['width'], element['y'])
                ]
                pygame.draw.polygon(surface, layer_color, points)
            elif element['type'] == 'tree':
                # Draw simple tree shapes
                trunk_rect = pygame.Rect(element['x'] + element['width']//3, element['y'], 
                                        element['width']//3, element['height']//2)
                pygame.draw.rect(surface, (101, 67, 33), trunk_rect)
                # Tree crown
                crown_center = (element['x'] + element['width']//2, element['y'] - element['height']//4)
                pygame.draw.circle(surface, layer_color, crown_center, element['width']//2)

class ScreenShake:
    """Simple screen shake effect for impacts"""
    
    def __init__(self):
        self.intensity = 0
        self.duration = 0
        self.offset_x = 0
        self.offset_y = 0
    
    def trigger(self, intensity: float = 5, duration: float = 0.3):
        """Trigger screen shake"""
        self.intensity = intensity
        self.duration = duration
    
    def update(self, dt: float):
        """Update shake effect"""
        if self.duration > 0:
            self.duration -= dt
            self.offset_x = random.uniform(-self.intensity, self.intensity) * (self.duration / 0.3)
            self.offset_y = random.uniform(-self.intensity, self.intensity) * (self.duration / 0.3)
        else:
            self.offset_x = 0
            self.offset_y = 0
    
    def apply_offset(self, surface):
        """Apply shake offset to surface"""
        if self.duration > 0:
            return pygame.transform.translate(surface, (int(self.offset_x), int(self.offset_y)))
        return surface

# Initialize enhanced graphics systems
particle_system = ParticleSystem()
screen_shake = ScreenShake()
day_night_cycle = DayNightCycle(cycle_duration_frames=3600) # 1 minute cycle

# Create background layers
background_layers = [
    BackgroundLayer("mountain", [
        {'type': 'mountain', 'x': random.uniform(0, SCREEN_WIDTH), 'y': GROUND_Y, 
         'width': random.uniform(150, 250), 'height': random.uniform(80, 120)}
        for _ in range(3)
    ], 0.2),
    BackgroundLayer("tree", [
        {'type': 'tree', 'x': random.uniform(0, SCREEN_WIDTH), 'y': GROUND_Y - 20,
         'width': random.uniform(30, 50), 'height': random.uniform(40, 60)}
        for _ in range(5)
    ], 0.5)
]

# Decorative elements
flowers = []
for _ in range(15):
    flowers.append({
        'x': random.uniform(0, SCREEN_WIDTH),
        'y': GROUND_Y - random.uniform(5, 15),
        'color': random.choice([(255, 105, 180), (255, 182, 193), (238, 130, 238)])
    })

# ---------------------------
# Save Game System
# ---------------------------

@dataclass
class GameState:
    """Data structure for save game state"""
    score: int
    distance_score: float
    scroll_speed: float
    player_x: float
    player_y: float
    player_vy: float
    player_jumps_used: int
    frame_counter: int
    timestamp: float
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        return {
            'score': self.score,
            'distance_score': self.distance_score,
            'scroll_speed': self.scroll_speed,
            'player_x': self.player_x,
            'player_y': self.player_y,
            'player_vy': self.player_vy,
            'player_jumps_used': self.player_jumps_used,
            'frame_counter': self.frame_counter,
            'timestamp': self.timestamp
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'GameState':
        """Create from dictionary"""
        return cls(
            score=data['score'],
            distance_score=data['distance_score'],
            scroll_speed=data['scroll_speed'],
            player_x=data['player_x'],
            player_y=data['player_y'],
            player_vy=data['player_vy'],
            player_jumps_used=data.get('player_jumps_used', 0),
            frame_counter=data['frame_counter'],
            timestamp=data['timestamp']
        )

class SaveGame:
    """Handles save/load operations"""
    
    SAVE_FILE = "rododio_save.json"
    MAX_SAVES = 3
    
    @staticmethod
    def save_game(state: GameState) -> bool:
        """Save game state to file"""
        try:
            # Load existing saves
            saves = SaveGame.load_all_saves()
            
            # Add new save
            saves.append(state.to_dict())
            
            # Keep only the most recent saves
            saves = saves[-SaveGame.MAX_SAVES:]
            
            # Write to file
            with open(SaveGame.SAVE_FILE, 'w') as f:
                json.dump(saves, f, indent=2)
            
            return True
        except Exception as e:
            print(f"Failed to save game: {e}")
            return False
    
    @staticmethod
    def load_all_saves() -> List[Dict]:
        """Load all saved games"""
        try:
            if os.path.exists(SaveGame.SAVE_FILE):
                with open(SaveGame.SAVE_FILE, 'r') as f:
                    return json.load(f)
            return []
        except Exception as e:
            print(f"Failed to load saves: {e}")
            return []
    
    @staticmethod
    def get_latest_save() -> Optional[GameState]:
        """Get the most recent save"""
        saves = SaveGame.load_all_saves()
        if saves:
            return GameState.from_dict(saves[-1])
        return None
    
    @staticmethod
    def clear_saves() -> bool:
        """Clear all save files"""
        try:
            if os.path.exists(SaveGame.SAVE_FILE):
                os.remove(SaveGame.SAVE_FILE)
            return True
        except Exception as e:
            print(f"Failed to clear saves: {e}")
            return False

class Button:
    """Interactive button for menus"""
    
    def __init__(self, x: int, y: int, width: int, height: int, text: str, font):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.font = font
        self.hovered = False
        self.enabled = True
        
    def update(self, mouse_pos: Tuple[int, int]):
        """Update button state"""
        self.hovered = self.rect.collidepoint(mouse_pos) and self.enabled
    
    def draw(self, surface):
        """Draw the button"""
        # Button color and size based on state
        if not self.enabled:
            color = (150, 150, 150)
            rect = self.rect
        elif self.hovered:
            color = (100, 150, 200)
            rect = self.rect.inflate(4, 4) # Slightly larger on hover
        else:
            color = (80, 120, 160)
            rect = self.rect
        
        # Draw button background
        pygame.draw.rect(surface, color, rect, border_radius=8)
        pygame.draw.rect(surface, (40, 40, 40), rect, 2, border_radius=8)
        
        # Draw text
        text_color = (255, 255, 255) if self.enabled else (200, 200, 200)
        text_surface = self.font.render(self.text, True, text_color)
        text_rect = text_surface.get_rect(center=self.rect.center)
        surface.blit(text_surface, text_rect)
    
    def is_clicked(self, mouse_pos: Tuple[int, int]) -> bool:
        """Check if button was clicked"""
        return self.rect.collidepoint(mouse_pos) and self.enabled

# ---------------------------
# Enhanced Game object classes
# ---------------------------

@dataclass
class Obstacle:
    """Simple obstacle class"""
    x: float
    y: float
    speed: float
    width: int = random.randint(30, 70)
    height: int = random.randint(40, 90)
    rect: pygame.Rect = field(default_factory=lambda: pygame.Rect(0,0,0,0))

    def __post_init__(self):
        self.rect = pygame.Rect(self.x, self.y - self.height, self.width, self.height)

    def update(self, scroll_speed: float):
        self.x -= scroll_speed
        self.rect.topleft = (int(self.x), int(self.y - self.height))

    def draw(self, surface):
        pygame.draw.rect(surface, OBSTACLE_COLOR, self.rect, border_radius=5)

@dataclass
class Star:
    """Collectible star class"""
    x: float
    y: float
    speed: float
    size: int = 15
    collected: bool = False
    rect: pygame.Rect = field(default_factory=lambda: pygame.Rect(0,0,0,0))
    
    def __post_init__(self):
        self.rect = pygame.Rect(self.x - self.size, self.y - self.size, self.size*2, self.size*2)

    def update(self, scroll_speed: float) -> bool:
        self.x -= scroll_speed
        self.rect.center = (int(self.x), int(self.y))
        return not self.collected

    def draw(self, surface):
        if not self.collected:
            # draw a simple 5-point star
            points = []
            for i in range(5):
                angle = math.radians(i * 72 + 90)
                outer_x = self.x + math.cos(angle) * self.size
                outer_y = self.y + math.sin(angle) * self.size
                points.append((outer_x, outer_y))
                
                angle += math.radians(36)
                inner_x = self.x + math.cos(angle) * self.size * 0.5
                inner_y = self.y + math.sin(angle) * self.size * 0.5
                points.append((inner_x, inner_y))
            pygame.draw.polygon(surface, STAR_COLOR, points)


@dataclass
class Powerup:
    """A collectible powerup that grants temporary flying/invulnerability"""
    x: float
    y: float
    speed: float
    size: int = 18
    rect: pygame.Rect = field(default_factory=lambda: pygame.Rect(0,0,0,0))

    def __post_init__(self):
        self.rect = pygame.Rect(self.x - self.size, self.y - self.size, self.size*2, self.size*2)

    def update(self, scroll_speed: float) -> bool:
        self.x -= scroll_speed
        self.rect.center = (int(self.x), int(self.y))
        return True

    def draw(self, surface):
        # Draw a glowing wing-like powerup: circle with wing marks
        center = (int(self.x), int(self.y))
        pygame.draw.circle(surface, (180, 230, 255), center, self.size)
        pygame.draw.circle(surface, (255, 255, 255), center, self.size-4)
        # simple wing strokes
        wing_color = (140, 200, 255)
        pygame.draw.polygon(surface, wing_color, [(self.x - self.size//2, self.y), (self.x - self.size - 4, self.y - 6), (self.x - self.size + 2, self.y + 6)])
        pygame.draw.polygon(surface, wing_color, [(self.x + self.size//2, self.y), (self.x + self.size + 4, self.y - 6), (self.x + self.size - 2, self.y + 6)])

class Player:
    """
    Enhanced Player "Rododio" with improved animations and effects
    """
    def __init__(self):
        self.width = PLAYER_WIDTH
        self.height = PLAYER_HEIGHT
        self.x = 120
        self.y = GROUND_Y - self.height
        self.vy = 0.0
        self.on_ground = True
        self.color = Rododio_COLOR
        self.rect = pygame.Rect(self.x, self.y, self.width, self.height)
        self.jump_animation_timer = 0
        self.expression = "happy"  # happy, sad, excited

        # Double-jump state
        self.max_jumps = 2
        self.jumps_used = 0
        # Flying (power-up) state
        self.fly_time_remaining = 0.0
        self.is_flying = False

    def update(self):
        # physics update
        self.vy += GRAVITY
        self.y += self.vy

        # flying state is handled by main loop decrementing fly_time_remaining,
        # but keep is_flying consistent here as well
        if self.fly_time_remaining > 0:
            self.is_flying = True
        else:
            self.is_flying = False

        # ground collision
        if self.y >= GROUND_Y - self.height:
            landed = not self.on_ground
            self.y = GROUND_Y - self.height
            self.vy = 0
            self.on_ground = True
            # Reset double-jump on landing
            if landed:
                self.jumps_used = 0
            # Trigger landing particles
            if abs(self.vy) < 0.1 and self.jump_animation_timer > 0:
                particle_system.create_jump_particles(self.x + self.width//2, self.y + self.height)
        else:
            self.on_ground = False

        # Update jump animation
        if self.jump_animation_timer > 0:
            self.jump_animation_timer -= 1

        # update rect for collision detection
        self.rect.topleft = (int(self.x), int(self.y))

    def jump(self):
        # Allow initial jump from ground or mid-air jump if jumps remain
        if self.on_ground or self.jumps_used < self.max_jumps:
            # Distinguish first jump vs double jump
            if self.on_ground:
                self.vy = JUMP_VELOCITY
                self.jumps_used = 1
            else:
                # double-jump: slightly reduced force for nicer feel
                self.vy = JUMP_VELOCITY * 0.85
                self.jumps_used += 1
            self.on_ground = False
            self.jump_animation_timer = 10
            self.expression = "excited"
            # Create jump particles (different intensity for double-jump)
            particle_system.create_jump_particles(self.x + self.width//2, self.y + self.height)
            try:
                jump_sound.play()
            except Exception:
                pass

    def draw(self, surface):
        # Choose color based on state (simple palette)
        if self.expression == "sad":
            body_color = (200, 150, 90)
        elif self.expression == "excited":
            body_color = Rododio_JUMP_COLOR
        elif not self.on_ground:
            body_color = Rododio_JUMP_COLOR
        else:
            body_color = self.color

        # Anchor everything to the player's bounding rect (self.x, self.y, width, height)
        pad_x = 6
        pad_bottom = 4

        # Feet dimensions (stay within bounding box)
        foot_h = max(8, int(self.height * 0.14))
        foot_w = max(10, int((self.width - 2 * pad_x) / 2.6))

        # Head size as fraction of height so it fits well
        head_radius = int(self.height * 0.32)
        head_cx = int(self.x + self.width * 0.5)
        head_cy = int(self.y + head_radius)
        head_center = (head_cx, head_cy)

        # Body area: below head and above feet
        body_top = head_cy + head_radius // 2
        body_bottom = self.y + self.height - foot_h - pad_bottom
        body_h = max(6, int(body_bottom - body_top))
        body_rect = pygame.Rect(int(self.x + pad_x), int(body_top), int(self.width - 2 * pad_x), int(body_h))

        # Shadow under feet (soft ellipse) — centered at bottom of bounding box
        shadow_w = int(self.width * 0.7)
        shadow_h = max(6, int(foot_h * 0.6))
        shadow_x = int(self.x + (self.width - shadow_w) / 2)
        shadow_y = int(self.y + self.height - shadow_h - 2)
        pygame.draw.ellipse(surface, (28, 28, 28), (shadow_x, shadow_y, shadow_w, shadow_h))

        # Draw body (rounded oval)
        pygame.draw.ellipse(surface, body_color, body_rect)

        # Arms — small rounded
        arm_w = max(8, int(self.width * 0.14))
        arm_h = max(10, int(body_rect.height * 0.45))
        left_arm = pygame.Rect(body_rect.left - arm_w // 2, body_rect.top + 6, arm_w, arm_h)
        right_arm = pygame.Rect(body_rect.right - arm_w // 2, body_rect.top + 6, arm_w, arm_h)
        pygame.draw.ellipse(surface, body_color, left_arm)
        pygame.draw.ellipse(surface, body_color, right_arm)

        # Draw head with face patch
        face_color = (255, 245, 220) if self.expression != "sad" else (240, 220, 200)
        pygame.draw.circle(surface, face_color, head_center, head_radius)
        pygame.draw.circle(surface, body_color, head_center, head_radius, 2)

        # Ears
        ear_r = max(3, head_radius // 5)
        pygame.draw.circle(surface, body_color, (head_cx - head_radius + 6, head_cy - 6), ear_r)
        pygame.draw.circle(surface, body_color, (head_cx + head_radius - 6, head_cy - 6), ear_r)

        # Eyes: simple rounded pupils with highlights
        eye_w = max(6, head_radius // 3)
        eye_h = max(8, head_radius // 2)
        eye_y = head_cy - 2
        left_eye = pygame.Rect(head_cx - eye_w - 6, eye_y - eye_h // 2, eye_w, eye_h)
        right_eye = pygame.Rect(head_cx + 6, eye_y - eye_h // 2, eye_w, eye_h)
        pygame.draw.ellipse(surface, (30, 30, 30), left_eye)
        pygame.draw.ellipse(surface, (30, 30, 30), right_eye)
        # highlights
        pygame.draw.circle(surface, (255, 255, 255), (left_eye.centerx - 2, left_eye.centery - 3), 2)
        pygame.draw.circle(surface, (255, 255, 255), (right_eye.centerx - 2, right_eye.centery - 3), 2)

        # Cheeks
        cheek_r = max(3, head_radius // 6)
        pygame.draw.circle(surface, (255, 180, 190), (head_cx - head_radius // 2 + 2, head_cy + 4), cheek_r)
        pygame.draw.circle(surface, (255, 180, 190), (head_cx + head_radius // 2 - 2, head_cy + 4), cheek_r)

        # Mouth
        if self.expression == "sad":
            pygame.draw.arc(surface, (100, 30, 30), (head_cx - 8, head_cy + 4, 16, 8), 0, math.pi, 2)
        elif self.expression == "excited":
            pygame.draw.arc(surface, (50, 160, 50), (head_cx - 10, head_cy, 20, 14), math.pi, 2 * math.pi, 3)
        else:
            pygame.draw.arc(surface, (150, 40, 40), (head_cx - 8, head_cy + 2, 16, 10), math.pi, 2 * math.pi, 2)

        # Feet — placed to exactly align with the bottom of bounding box
        left_foot = pygame.Rect(int(self.x + pad_x + 6), int(self.y + self.height - foot_h - pad_bottom), foot_w, foot_h)
        right_foot = pygame.Rect(int(self.x + self.width - pad_x - foot_w - 6), int(self.y + self.height - foot_h - pad_bottom), foot_w, foot_h)
        pygame.draw.ellipse(surface, (80, 60, 40), left_foot)
        pygame.draw.ellipse(surface, (80, 60, 40), right_foot)

        # Subtle jump animation: slightly raise shadow and tuck feet
        if self.jump_animation_timer > 0:
            # draw a lighter smaller shadow while in air
            s_w = int(shadow_w * 0.6)
            s_h = max(4, int(shadow_h * 0.5))
            s_x = int(self.x + (self.width - s_w) / 2)
            s_y = int(self.y + self.height - s_h - 6)
            pygame.draw.ellipse(surface, (22, 22, 22), (s_x, s_y, s_w, s_h))

        # Reset expression after excited state times out
        if self.expression == "excited" and self.jump_animation_timer <= 0:
            self.expression = "happy"

# ---------------------------
# Game state and helper functions
# ---------------------------

def draw_gradient_sky(surface, cycle: DayNightCycle):
    """Draws a vertical gradient for the sky"""
    top_color = cycle.get_color("sky_top")
    bottom_color = cycle.get_color("sky_bottom")
    for y in range(GROUND_Y):
        # Interpolate color
        r = top_color[0] + (bottom_color[0] - top_color[0]) * y / GROUND_Y
        g = top_color[1] + (bottom_color[1] - top_color[1]) * y / GROUND_Y
        b = top_color[2] + (bottom_color[2] - top_color[2]) * y / GROUND_Y
        pygame.draw.line(surface, (int(r), int(g), int(b)), (0, y), (SCREEN_WIDTH, y))


def draw_background(surface, scroll_speed, cycle: DayNightCycle):
    draw_gradient_sky(surface, cycle)
    
    # Update and draw parallax background layers
    for layer in background_layers:
        layer.update(scroll_speed)
        layer.draw(surface, cycle)

    # ground
    pygame.draw.rect(surface, cycle.get_color("ground"), (0, GROUND_Y, SCREEN_WIDTH, SCREEN_HEIGHT - GROUND_Y))
    # a little grass detail
    grass_color = cycle.get_color("grass")
    for i in range(0, SCREEN_WIDTH, 20):
        pygame.draw.line(surface, grass_color, (i, GROUND_Y), (i + 2, GROUND_Y - 5), 2)
    
    # Draw decorative flowers
    for flower in flowers:
        flower['x'] -= scroll_speed
        if flower['x'] < -5:
            flower['x'] = SCREEN_WIDTH + 5
        pygame.draw.circle(surface, flower['color'], (int(flower['x']), int(flower['y'])), 3)
        pygame.draw.circle(surface, (255, 255, 0), (int(flower['x']), int(flower['y'])), 1)


def spawn_obstacle(last_x, current_speed):
    # spawn the next obstacle some distance ahead with random gap
    gap = random.randint(int(OBSTACLE_MIN_GAP - current_speed*20), int(OBSTACLE_MAX_GAP - current_speed*15))
    new_x = max(last_x + gap, SCREEN_WIDTH + 60)
    return Obstacle(new_x, GROUND_Y, speed=current_speed)


def spawn_star(scroll_speed):
    # spawn a star at a friendly height
    sx = SCREEN_WIDTH + random.randint(40, 120)
    sy = GROUND_Y - random.randint(110, 160)
    return Star(sx, sy, scroll_speed)


def spawn_powerup(scroll_speed):
    sx = SCREEN_WIDTH + random.randint(80, 160)
    sy = GROUND_Y - random.randint(140, 200)
    return Powerup(sx, sy, scroll_speed)

# ---------------------------
# Main game logic
# ---------------------------
def run_game():
    # Game states: 'start', 'playing', 'gameover', 'continue_menu'
    state = 'start'
    player = Player()
    obstacles: List[Obstacle] = []
    stars: List[Star] = []
    powerups: List[Powerup] = []
    frame_counter = 0
    score = 0
    distance_score = 0.0
    scroll_speed = INITIAL_SCROLL_SPEED
    lives = 3
    fly_score_acc = 0.0
    
    # --- Menu Buttons ---
    start_button = Button(SCREEN_WIDTH // 2 - 100, 280, 200, 50, "New Game", font_med)
    continue_button = Button(SCREEN_WIDTH // 2 - 100, 340, 200, 50, "Continue", font_med)
    
    # Seed first obstacle
    last_obstacle_x = SCREEN_WIDTH + 200
    obstacles.append(spawn_obstacle(last_obstacle_x, scroll_speed))
    last_obstacle_x = obstacles[-1].x

    # Start screen loop
    while True:
        if state == 'start':
            # --- Start Screen Logic ---
            mouse_pos = pygame.mouse.get_pos()
            
            # Check for saved games to enable/disable continue button
            has_saves = bool(SaveGame.get_latest_save())
            continue_button.enabled = has_saves
            
            start_button.update(mouse_pos)
            continue_button.update(mouse_pos)
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.MOUSEBUTTONDOWN:
                    if start_button.is_clicked(mouse_pos):
                        # --- Start New Game ---
                        state = 'playing'
                        player = Player()
                        obstacles = []
                        stars = []
                        powerups = []
                        frame_counter = 0
                        score = 0
                        distance_score = 0.0
                        scroll_speed = INITIAL_SCROLL_SPEED
                        lives = 3
                        last_obstacle_x = SCREEN_WIDTH + 200
                        obstacles.append(spawn_obstacle(last_obstacle_x, scroll_speed))
                        last_obstacle_x = obstacles[-1].x
                        SaveGame.clear_saves() # Clear old saves on new game
                    elif continue_button.is_clicked(mouse_pos):
                        state = 'continue_menu'

            # --- Draw Start Screen ---
            draw_background(screen, 0, day_night_cycle) # No scroll on start screen
            title = font_big.render("Rododio's Bouncy Adventure", True, TEXT_COLOR)
            credit = font_small.render("A cheerful parkour game for Rododio (age 6).", True, TEXT_COLOR)
            screen.blit(title, ((SCREEN_WIDTH - title.get_width()) // 2, 80))
            screen.blit(credit, ((SCREEN_WIDTH - credit.get_width()) // 2, 150))
            
            start_button.draw(screen)
            continue_button.draw(screen)

            # draw a preview of Rododio
            player_preview = Player()
            player_preview.x = SCREEN_WIDTH // 2 - 20
            player_preview.y = GROUND_Y - player_preview.height - 6
            player_preview.draw(screen)

            pygame.display.flip()
            clock.tick(FPS)
            continue

        # main playing loop
        if state == 'playing':
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                # Only control: spacebar to jump
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        player.jump()

            # update game speed gradually (gentle increase)
            if scroll_speed < MAX_SCROLL_SPEED:
                scroll_speed = min(MAX_SCROLL_SPEED, scroll_speed + SPEED_INCREASE_RATE)

            # spawn obstacles occasionally based on last obstacle position
            if last_obstacle_x < SCREEN_WIDTH + 200:
                # only spawn when previous obstacle has moved left enough
                new_obs = spawn_obstacle(last_obstacle_x, scroll_speed)
                obstacles.append(new_obs)
                last_obstacle_x = new_obs.x

            # also spawn stars randomly
            if random.random() < STAR_SPAWN_CHANCE:
                stars.append(spawn_star(scroll_speed))

            # spawn powerups rarely
            if random.random() < POWERUP_SPAWN_CHANCE:
                powerups.append(spawn_powerup(scroll_speed))

            # update player
            player.update()

            # Update enhanced graphics systems
            particle_system.update()
            day_night_cycle.update()
            dt = clock.get_time() / 1000.0
            screen_shake.update(dt)
            # decrement flying timer
            if player.fly_time_remaining > 0:
                player.fly_time_remaining = max(0.0, player.fly_time_remaining - dt)
            # keep is_flying flag in sync
            player.is_flying = player.fly_time_remaining > 0

            # update obstacles
            remove_obs = []
            for obs in obstacles:
                obs.update(scroll_speed)
                if obs.x + obs.width < -50:
                    remove_obs.append(obs)
                # collision detection: AABB between player.rect and obstacle.rect
                if player.rect.colliderect(obs.rect):
                    if player.is_flying:
                        # While flying, pass through and destroy obstacle for safety
                        try:
                            collect_sound.play()
                        except Exception:
                            pass
                        particle_system.create_collect_particles(obs.x + obs.width/2, obs.y - obs.height/2)
                        score += 2
                        remove_obs.append(obs)
                        continue
                    # Crash -> go to gameover
                    try:
                        crash_sound.play()
                    except Exception:
                        pass
                    # Add crash effects
                    particle_system.create_collision_particles(player.rect.centerx, player.rect.centery)
                    screen_shake.trigger()
                    player.expression = "sad"
                    state = 'gameover'
                    gameover_message = f"Great run, Rododio! Your score: {score}"
                    break
            for r in remove_obs:
                try:
                    obstacles.remove(r)
                except ValueError:
                    pass

            # update stars (handle collection)
            remove_stars = []
            for star in stars:
                alive = star.update(scroll_speed)
                if not alive:
                    remove_stars.append(star)
                    continue
                # detect collision - generous radius check
                if player.rect.colliderect(star.rect) and not star.collected:
                    star.collected = True
                    try:
                        collect_sound.play()
                    except Exception:
                        pass
                    # Add collection effects
                    particle_system.create_collect_particles(star.rect.centerx, star.rect.centery)
                    player.expression = "excited"
                    score += 1  # increment score for each collected star

                # if star moves off-screen, remove
                if star.x < -50:
                    remove_stars.append(star)
            for rs in remove_stars:
                try:
                    stars.remove(rs)
                except ValueError:
                    pass

            # update powerups
            remove_powerups = []
            for pu in powerups:
                pu.update(scroll_speed)
                if pu.x < -50:
                    remove_powerups.append(pu)
                # collect powerup
                if player.rect.colliderect(pu.rect):
                    try:
                        collect_sound.play()
                    except Exception:
                        pass
                    # grant flying power-up (extend remaining time)
                    player.fly_time_remaining = max(player.fly_time_remaining, 0.0) + FLY_POWERUP_DURATION
                    player.is_flying = True
                    particle_system.create_collect_particles(pu.x, pu.y)
                    remove_powerups.append(pu)
            for rp in remove_powerups:
                try:
                    powerups.remove(rp)
                except ValueError:
                    pass

            # slow distance-based score (optional small increment per frame)
            distance_score += scroll_speed * 0.01
            # combine both for display
            total_display_score = int(score + distance_score)

            # award score while flying (accumulate fractional points)
            if player.is_flying:
                fly_score_acc += dt * FLY_SCORE_PER_SECOND
                if fly_score_acc >= 1.0:
                    add_pts = int(fly_score_acc)
                    score += add_pts
                    fly_score_acc -= add_pts
            else:
                fly_score_acc = 0.0

            # --- Save game at milestones ---
            if total_display_score > 0 and total_display_score % 50 == 0:
                if 'last_saved_score' not in locals() or last_saved_score != total_display_score:
                    game_state = GameState(
                        score=score,
                        distance_score=distance_score,
                        scroll_speed=scroll_speed,
                        player_x=player.x,
                        player_y=player.y,
                        player_vy=player.vy,
                        player_jumps_used=player.jumps_used,
                        frame_counter=frame_counter,
                        timestamp=pygame.time.get_ticks() / 1000.0
                    )
                    SaveGame.save_game(game_state)
                    last_saved_score = total_display_score
                    print(f"Game saved at score {total_display_score}")

            # drawing
            game_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            draw_background(game_surface, scroll_speed, day_night_cycle)

            # draw stars behind player (parallax)
            for star in stars:
                star.draw(game_surface)
            # draw powerups
            for pu in powerups:
                pu.draw(game_surface)
            
            # Draw particles
            particle_system.draw(game_surface)

            # draw obstacles
            for obs in obstacles:
                obs.draw(game_surface)

            # draw ground marker
            pygame.draw.line(game_surface, (50, 50, 50), (0, GROUND_Y), (SCREEN_WIDTH, GROUND_Y), 2)

            # draw player
            player.draw(game_surface)

            # HUD (score & speed)
            # --- Animated Score ---
            if 'last_score' not in locals(): last_score = 0
            score_color = TEXT_COLOR
            if total_display_score > last_score:
                score_color = (255, 255, 0) # Highlight on increase
            score_text = font_med.render(f"Score: {total_display_score}", True, score_color)
            last_score = total_display_score

            speed_text = font_small.render(f"Speed", True, TEXT_COLOR)
            game_surface.blit(score_text, (12, 12))
            game_surface.blit(speed_text, (12, 46))
            
            # --- Speed Bar ---
            speed_bar_width = (scroll_speed - INITIAL_SCROLL_SPEED) / (MAX_SCROLL_SPEED - INITIAL_SCROLL_SPEED)
            speed_bar_width = min(1, max(0, speed_bar_width)) * 100
            pygame.draw.rect(game_surface, (200, 200, 200), (60, 50, 100, 10))
            pygame.draw.rect(game_surface, (255, 100, 100), (60, 50, speed_bar_width, 10))

            # Apply screen shake and draw to main screen
            screen.blit(game_surface, (screen_shake.offset_x, screen_shake.offset_y))
            pygame.display.flip()
            clock.tick(FPS)

            # advance frame counter and move obstacle spawn anchor
            frame_counter += 1
            # update last_obstacle_x for spawn logic to ensure spacing
            if obstacles:
                last_obstacle_x = obstacles[-1].x

            continue
        
        if state == 'continue_menu':
            # --- Continue Menu Logic ---
            saves = SaveGame.load_all_saves()
            save_buttons = [
                Button(SCREEN_WIDTH // 2 - 150, 150 + i * 60, 300, 50, 
                       f"Score: {s['score']} - Speed: {s['scroll_speed']:.1f}", font_small)
                for i, s in enumerate(saves)
            ]
            
            mouse_pos = pygame.mouse.get_pos()
            for btn in save_buttons:
                btn.update(mouse_pos)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.MOUSEBUTTONDOWN:
                    for i, btn in enumerate(save_buttons):
                        if btn.is_clicked(mouse_pos):
                            # --- Load selected save ---
                            loaded_state = GameState.from_dict(saves[i])
                            player.x = loaded_state.player_x
                            player.y = loaded_state.player_y
                            player.vy = loaded_state.player_vy
                            # restore double-jump state
                            player.jumps_used = loaded_state.player_jumps_used
                            score = loaded_state.score
                            distance_score = loaded_state.distance_score
                            scroll_speed = loaded_state.scroll_speed
                            frame_counter = loaded_state.frame_counter
                            obstacles = [] # Will respawn naturally
                            stars = []
                            powerups = []
                            last_obstacle_x = 0
                            state = 'playing'
            
            # --- Draw Continue Menu ---
            draw_background(screen, 0, day_night_cycle)
            title = font_big.render("Continue Game", True, TEXT_COLOR)
            screen.blit(title, ((SCREEN_WIDTH - title.get_width()) // 2, 80))
            for btn in save_buttons:
                btn.draw(screen)
            
            pygame.display.flip()
            clock.tick(FPS)
            continue

        # gameover screen
        if state == 'gameover':
            # --- Game Over Logic ---
            can_continue = lives > 0 and SaveGame.get_latest_save() is not None
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        if can_continue:
                            # --- Continue from last save ---
                            lives -= 1
                            latest_save = SaveGame.get_latest_save()
                            if latest_save:
                                player.x = latest_save.player_x
                                player.y = latest_save.player_y
                                player.vy = latest_save.player_vy
                                player.jumps_used = latest_save.player_jumps_used
                                powerups = []
                                score = latest_save.score
                                distance_score = latest_save.distance_score
                                scroll_speed = latest_save.scroll_speed
                                frame_counter = latest_save.frame_counter
                                obstacles = []
                                stars = []
                                last_obstacle_x = 0
                                state = 'playing'
                        else:
                            # --- Restart to start screen ---
                            state = 'start'

            # --- Draw Game Over Screen ---
            draw_background(screen, 0, day_night_cycle) # No scroll on gameover screen
            # present the final score nicely
            final_score_text = font_big.render("Great run, Rododio!", True, TEXT_COLOR)
            # use the last computed total score (score + distance_score)
            final_score_num = int(score + distance_score)
            score_line = font_med.render(f"Your score: {final_score_num}", True, TEXT_COLOR)
            
            if can_continue:
                retry_line = font_small.render(f"Press SPACE to continue (Lives: {lives})", True, TEXT_COLOR)
            else:
                retry_line = font_small.render("Press SPACE to return to menu", True, TEXT_COLOR)
            
            screen.blit(final_score_text, ((SCREEN_WIDTH - final_score_text.get_width()) // 2, 120))
            screen.blit(score_line, ((SCREEN_WIDTH - score_line.get_width()) // 2, 190))
            screen.blit(retry_line, ((SCREEN_WIDTH - retry_line.get_width()) // 2, 240))

            # draw a sad-but-cute Rododio to indicate the run ended
            sad_Rododio = Player()
            sad_Rododio.x = SCREEN_WIDTH // 2 - 24
            sad_Rododio.y = GROUND_Y - sad_Rododio.height
            # draw slightly hunched color
            sad_Rododio.draw(screen)

            pygame.display.flip()
            clock.tick(FPS)
            continue

# ---------------------------
# Entry point
# ---------------------------
if __name__ == "__main__":
    try:
        run_game()
    except Exception as e:
        # if something unexpected happens, print error and exit cleanly
        print("An unexpected error occurred:", e)
        pygame.quit()
        sys.exit()
