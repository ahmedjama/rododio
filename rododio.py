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
from array import array
from typing import List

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

# Jump physics
GRAVITY = 0.9
JUMP_VELOCITY = -15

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
# Game object classes
# ---------------------------

class Player:
    """
    Player "Rododio" is a collection of shapes represented primarily by a rectangle.
    Label in code: Rododio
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

    def update(self):
        # physics update
        self.vy += GRAVITY
        self.y += self.vy

        # ground collision
        if self.y >= GROUND_Y - self.height:
            self.y = GROUND_Y - self.height
            self.vy = 0
            self.on_ground = True
        else:
            self.on_ground = False

        # update rect for collision detection
        self.rect.topleft = (int(self.x), int(self.y))

    def jump(self):
        if self.on_ground:
            self.vy = JUMP_VELOCITY
            self.on_ground = False
            try:
                jump_sound.play()
            except Exception:
                pass

    def draw(self, surface):
        # Slight color change when jumping for visual feedback
        draw_color = Rododio_JUMP_COLOR if not self.on_ground else self.color

        # Draw a stylized Rododio using basic shapes: head circle + body rectangle + legs as small rects
        head_radius = int(self.width * 0.3)
        head_center = (int(self.x + self.width * 0.5), int(self.y + head_radius + 4))
        # body rect
        body_rect = pygame.Rect(int(self.x), int(self.y + head_radius + 8), self.width, int(self.height - head_radius - 8))
        # legs
        leg_w = int(self.width * 0.22)
        leg_h = int(self.height * 0.22)
        left_leg = pygame.Rect(body_rect.left + 6, body_rect.bottom - leg_h, leg_w, leg_h)
        right_leg = pygame.Rect(body_rect.right - leg_w - 6, body_rect.bottom - leg_h, leg_w, leg_h)

        # draw
        pygame.draw.rect(surface, draw_color, body_rect, border_radius=8)
        pygame.draw.circle(surface, (255, 240, 210), head_center, head_radius)  # face
        pygame.draw.rect(surface, (80, 60, 40), left_leg, border_radius=3)
        pygame.draw.rect(surface, (80, 60, 40), right_leg, border_radius=3)

        # small smile (simple)
        smile_start = (head_center[0] - 6, head_center[1] + 4)
        smile_end = (head_center[0] + 6, head_center[1] + 4)
        pygame.draw.arc(surface, (150, 40, 40), (head_center[0]-8, head_center[1]-2, 16, 12), math.pi, 2*math.pi, 2)

        # optional tiny name label near the character (for clarity in code)
        # (commented out visually to keep it clean, but left in code for reference)
        # label = font_small.render("Rododio", True, TEXT_COLOR)
        # surface.blit(label, (self.x, self.y - 18))


class Obstacle:
    """
    Simple, friendly obstacle such as bush, rock, or puddle.
    Represented by shape and a rect for collision detection.
    """
    def __init__(self, x, ground_y, kind=None, speed=INITIAL_SCROLL_SPEED):
        self.x = x
        self.ground_y = ground_y
        self.kind = kind if kind else random.choice(['bush', 'rock', 'puddle'])
        self.speed = speed
        # different sizes for variety
        if self.kind == 'bush':
            self.width = random.randint(40, 70)
            self.height = random.randint(30, 46)
        elif self.kind == 'rock':
            self.width = random.randint(28, 48)
            self.height = random.randint(20, 36)
        else:  # puddle
            self.width = random.randint(50, 90)
            self.height = random.randint(12, 20)

        self.y = ground_y - self.height
        self.rect = pygame.Rect(self.x, self.y, self.width, self.height)

    def update(self, scroll_speed):
        self.x -= scroll_speed
        self.rect.topleft = (int(self.x), int(self.y))

    def draw(self, surface):
        if self.kind == 'bush':
            # draw a rounded bush (two circles + rect)
            main_rect = pygame.Rect(int(self.x), int(self.y + self.height*0.25), self.width, int(self.height*0.75))
            pygame.draw.rect(surface, OBSTACLE_COLOR, main_rect, border_radius=int(self.height / 2))
            # little puffs
            pygame.draw.circle(surface, (90, 180, 80), (int(self.x + self.width*0.25), int(self.y + 6)), int(self.height*0.35))
            pygame.draw.circle(surface, (100, 185, 85), (int(self.x + self.width*0.6), int(self.y + 2)), int(self.height*0.4))
        elif self.kind == 'rock':
            # draw a rounded polygon-like rock
            pygame.draw.ellipse(surface, (120, 120, 120), (int(self.x), int(self.y), self.width, self.height))
        else:  # puddle
            pygame.draw.ellipse(surface, (70, 140, 200), (int(self.x), int(self.y + self.height*0.2), self.width, int(self.height*0.6)))
            # small ripple lines
            pygame.draw.ellipse(surface, (100, 170, 220), (int(self.x+8), int(self.y + self.height*0.35), int(self.width*0.6), int(self.height*0.3)), 1)

class Star:
    """
    Collectible reward: floating spinning star.
    When collected, it plays a pleasant sound and animates (shrinks + fades).
    """
    def __init__(self, x, y, speed):
        self.x = x
        self.y = y
        self.base_y = y
        self.speed = speed
        self.size = 18
        self.angle = 0.0
        self.collected = False
        self.collect_timer = 0.0  # animation progress
        self.rect = pygame.Rect(self.x - self.size // 2, self.y - self.size // 2, self.size, self.size)

    def update(self, scroll_speed):
        # Slight bobbing animation and slow spin
        self.angle += 6.0
        self.y = self.base_y + 6.0 * math.sin(pygame.time.get_ticks() * 0.003 + self.x * 0.01)
        self.x -= scroll_speed
        self.rect.topleft = (int(self.x - self.size // 2), int(self.y - self.size // 2))

        # if collected, progress animation
        if self.collected:
            self.collect_timer += 1.0  # frames
            # shrink and fade out over 20 frames
            if self.collect_timer > 20:
                # end-of-life
                return False
        # keep alive
        return True

    def draw(self, surface):
        # draw a simple 5-pointed star using polygon points around center
        sx = int(self.x)
        sy = int(self.y)
        r_outer = int(self.size * (1.0 - 0.03 * self.collect_timer))
        r_inner = int(r_outer * 0.45)
        points = []
        for i in range(10):
            angle = i * math.pi / 5.0 + math.radians(self.angle)
            r = r_outer if i % 2 == 0 else r_inner
            px = sx + int(math.cos(angle) * r)
            py = sy + int(math.sin(angle) * r)
            points.append((px, py))

        # flicker color slightly when collected
        if self.collected:
            draw_color = (255, 240, 180)
        else:
            draw_color = STAR_COLOR

        pygame.draw.polygon(surface, draw_color, points)
        # small glow
        pygame.draw.circle(surface, (255, 255, 200), (sx, sy), int(r_outer * 0.25), 0)

# ---------------------------
# Game state and helper functions
# ---------------------------

def draw_background(surface):
    surface.fill(SKY_COLOR)
    # ground
    pygame.draw.rect(surface, GROUND_COLOR, (0, GROUND_Y, SCREEN_WIDTH, SCREEN_HEIGHT - GROUND_Y))
    # small clouds for charm
    t = pygame.time.get_ticks() * 0.0002
    cloud_x = int((math.sin(t) + 1) * 100)
    for i in range(3):
        cx = (i * 300 + (cloud_x * (i+1) * 0.6)) % (SCREEN_WIDTH + 200) - 100
        cy = 60 + (i * 20)
        pygame.draw.ellipse(surface, (255, 255, 255), (cx, cy, 120, 40))
        pygame.draw.ellipse(surface, (255, 255, 255), (cx+30, cy-10, 80, 30))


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

# ---------------------------
# Main game logic
# ---------------------------
def run_game():
    # Game states: 'start', 'playing', 'gameover'
    state = 'start'
    player = Player()
    obstacles: List[Obstacle] = []
    stars: List[Star] = []
    frame_counter = 0
    score = 0
    distance_score = 0.0
    scroll_speed = INITIAL_SCROLL_SPEED

    # Seed first obstacle
    last_obstacle_x = SCREEN_WIDTH + 200
    obstacles.append(spawn_obstacle(last_obstacle_x, scroll_speed))
    last_obstacle_x = obstacles[-1].x

    # Start screen loop
    while True:
        if state == 'start':
            # show start screen
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        # begin playing
                        state = 'playing'
                        player = Player()
                        obstacles = []
                        stars = []
                        frame_counter = 0
                        score = 0
                        distance_score = 0.0
                        scroll_speed = INITIAL_SCROLL_SPEED
                        last_obstacle_x = SCREEN_WIDTH + 200
                        obstacles.append(spawn_obstacle(last_obstacle_x, scroll_speed))
                        last_obstacle_x = obstacles[-1].x

            # Draw start screen
            draw_background(screen)
            title = font_big.render("Rododio's Bouncy Adventure", True, TEXT_COLOR)
            instr = font_med.render("Press SPACE to start — Just press SPACE to jump!", True, TEXT_COLOR)
            credit = font_small.render("A cheerful parkour game for Rododio (age 6).", True, TEXT_COLOR)
            screen.blit(title, ((SCREEN_WIDTH - title.get_width()) // 2, 80))
            screen.blit(instr, ((SCREEN_WIDTH - instr.get_width()) // 2, 160))
            screen.blit(credit, ((SCREEN_WIDTH - credit.get_width()) // 2, 220))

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

            # update player
            player.update()

            # update obstacles
            remove_obs = []
            for obs in obstacles:
                obs.update(scroll_speed)
                if obs.x + obs.width < -50:
                    remove_obs.append(obs)
                # collision detection: AABB between player.rect and obstacle.rect
                if player.rect.colliderect(obs.rect):
                    # Crash -> go to gameover
                    try:
                        crash_sound.play()
                    except Exception:
                        pass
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
                    score += 1  # increment score for each collected star

                # if star moves off-screen, remove
                if star.x < -50:
                    remove_stars.append(star)
            for rs in remove_stars:
                try:
                    stars.remove(rs)
                except ValueError:
                    pass

            # slow distance-based score (optional small increment per frame)
            distance_score += scroll_speed * 0.01
            # combine both for display
            total_display_score = int(score + distance_score)

            # drawing
            draw_background(screen)

            # draw stars behind player (parallax)
            for star in stars:
                star.draw(screen)

            # draw obstacles
            for obs in obstacles:
                obs.draw(screen)

            # draw ground marker
            pygame.draw.line(screen, (50, 50, 50), (0, GROUND_Y), (SCREEN_WIDTH, GROUND_Y), 2)

            # draw player
            player.draw(screen)

            # HUD (score & speed)
            score_text = font_med.render(f"Score: {total_display_score}", True, TEXT_COLOR)
            speed_text = font_small.render(f"Speed: {scroll_speed:.2f}", True, TEXT_COLOR)
            screen.blit(score_text, (12, 12))
            screen.blit(speed_text, (12, 46))

            pygame.display.flip()
            clock.tick(FPS)

            # advance frame counter and move obstacle spawn anchor
            frame_counter += 1
            # update last_obstacle_x for spawn logic to ensure spacing
            if obstacles:
                last_obstacle_x = obstacles[-1].x

            continue

        # gameover screen
        if state == 'gameover':
            # show final score and allow restart on SPACE
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE:
                        # restart to start screen
                        state = 'start'

            draw_background(screen)
            # present the final score nicely
            final_score_text = font_big.render("Great run, Rododio!", True, TEXT_COLOR)
            # use the last computed total score (score + distance_score)
            final_score_num = int(score + distance_score)
            score_line = font_med.render(f"Your score: {final_score_num}", True, TEXT_COLOR)
            retry_line = font_small.render("Press SPACE to play again", True, TEXT_COLOR)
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
