import pygame
import os
import json
import random
import math
from noise import pnoise2
from collections import defaultdict

# 初始化Pygame
pygame.init()

# 常量定义
WIDTH, HEIGHT = 1280, 720
BLOCK_SIZE = 20
CHUNK_SIZE = 16  # 区块大小
RENDER_DISTANCE = 8  # 渲染区块数量
FPS = 60

# 颜色定义
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
WATER_COLOR = (30, 144, 255)
SKY_COLOR_DAY = (135, 206, 235)
SKY_COLOR_NIGHT = (0, 0, 50)

# 时间常量
DAY_LENGTH = 60 * 60  # 一天的帧数
SUNRISE_TIME = DAY_LENGTH // 4
SUNSET_TIME = 3 * DAY_LENGTH // 4

# 区块类
class Chunk:
    def __init__(self, cx, cy):
        self.cx = cx
        self.cy = cy
        self.blocks = [[None for _ in range(CHUNK_SIZE)] for _ in range(CHUNK_SIZE)]
        self.modified = False

# 方块类
class Block:
    def __init__(self, name, path, size, collidable=True, fluid=False, viscosity=0):
        self.name = name
        self.texture = pygame.transform.scale(pygame.image.load(path), (size, size)) if path else None
        self.collidable = collidable
        self.fluid = fluid
        self.viscosity = viscosity

    def draw(self, win, x, y):
        if self.texture:
            win.blit(self.texture, (x, y))
        elif self.fluid:
            pygame.draw.rect(win, WATER_COLOR, (x, y, BLOCK_SIZE, BLOCK_SIZE))

# 实体基类
class Entity:
    def __init__(self, x, y, size):
        self.x, self.y = x, y
        self.size = size
        self.rect = pygame.Rect(x, y, size, size)
        self.velocity = [0, 0]
        self.on_ground = False

    def move(self, world, dx, dy):
        # X轴移动
        self.rect.x += dx
        for chunk in world.get_chunks_around(self):
            for y in range(chunk.cy * CHUNK_SIZE, (chunk.cy + 1) * CHUNK_SIZE):
                for x in range(chunk.cx * CHUNK_SIZE, (chunk.cx + 1) * CHUNK_SIZE):
                    if world.get_block(x, y) and world.blocks[world.get_block(x, y)].collidable:
                        block_rect = pygame.Rect(x * BLOCK_SIZE, y * BLOCK_SIZE, BLOCK_SIZE, BLOCK_SIZE)
                        if self.rect.colliderect(block_rect):
                            if dx > 0:
                                self.rect.right = block_rect.left
                            elif dx < 0:
                                self.rect.left = block_rect.right
                            self.velocity[0] = 0

        # Y轴移动
        self.rect.y += dy
        self.on_ground = False
        for chunk in world.get_chunks_around(self):
            for y in range(chunk.cy * CHUNK_SIZE, (chunk.cy + 1) * CHUNK_SIZE):
                for x in range(chunk.cx * CHUNK_SIZE, (chunk.cx + 1) * CHUNK_SIZE):
                    if world.get_block(x, y) and world.blocks[world.get_block(x, y)].collidable:
                        block_rect = pygame.Rect(x * BLOCK_SIZE, y * BLOCK_SIZE, BLOCK_SIZE, BLOCK_SIZE)
                        if self.rect.colliderect(block_rect):
                            if dy > 0:
                                self.rect.bottom = block_rect.top
                                self.on_ground = True
                            elif dy < 0:
                                self.rect.top = block_rect.bottom
                            self.velocity[1] = 0

        self.x, self.y = self.rect.x, self.rect.y

    def update(self, world):
        self.velocity[1] = min(self.velocity[1] + 0.5, 10)  # 重力
        self.move(world, self.velocity[0], self.velocity[1])

# 玩家类
class Player(Entity):
    def __init__(self, x, y, size):
        super().__init__(x, y, size)
        self.speed = 5
        self.health = 100
        self.max_health = 100
        self.bed_pos = None
        self.inventory = Inventory()
        self.jump_power = -12
        self.coyote_time = 0

    def handle_input(self, world):
        keys = pygame.key.get_pressed()

        # 水平移动
        self.velocity[0] = (keys[pygame.K_d] - keys[pygame.K_a]) * self.speed

        # 跳跃
        if keys[pygame.K_SPACE] and (self.on_ground or self.coyote_time > 0):
            self.velocity[1] = self.jump_power
            self.coyote_time = 0

        # 更新土狼时间
        self.coyote_time = 5 if self.on_ground else max(0, self.coyote_time - 1)

    def update(self, world):
        super().update(world)
        self.handle_input(world)

# 世界类
class World:
    def __init__(self):
        self.chunks = defaultdict(lambda: None)
        self.blocks = {
            "air": Block("air", None, BLOCK_SIZE, collidable=False),
            "grass": Block("grass", "grass.png", BLOCK_SIZE),
            "dirt": Block("dirt", "dirt.png", BLOCK_SIZE),
            "stone": Block("stone", "stone.png", BLOCK_SIZE),
            "water": Block("water", None, BLOCK_SIZE, collidable=False, fluid=True, viscosity=2),
            "sand": Block("sand", "sand.png", BLOCK_SIZE),
            "log": Block("log", "log.png", BLOCK_SIZE),
            "leaves": Block("leaves", "leaves.png", BLOCK_SIZE, collidable=False)
        }
        self.time = 0

        # 预生成世界
        for cx in range(-RENDER_DISTANCE, RENDER_DISTANCE):
            for cy in range(-RENDER_DISTANCE, RENDER_DISTANCE):
                self.generate_chunk(cx, cy)

    def generate_chunk(self, cx, cy):
        chunk = Chunk(cx, cy)
        for y in range(CHUNK_SIZE):
            for x in range(CHUNK_SIZE):
                wx = cx * CHUNK_SIZE + x
                wy = cy * CHUNK_SIZE + y

                # 基础地形生成
                height = int(64 + pnoise2(wx / 100, wy / 100, octaves=4) * 20)
                if wy > height:
                    chunk.blocks[y][x] = "stone"
                elif wy == height:
                    chunk.blocks[y][x] = "grass"
                    # 生成树木
                    if random.random() < 0.02 and height < 100:
                        for ty in range(3):
                            self.set_block(wx, wy - ty - 1, "log")
                        for tx in range(-2, 3):
                            for ty in range(-2, 3):
                                if abs(tx) + abs(ty) < 4:
                                    self.set_block(wx + tx, wy - 4 + ty, "leaves")
                elif wy > height - 4:
                    chunk.blocks[y][x] = "dirt"
                elif wy < 60:
                    chunk.blocks[y][x] = "water"

        self.chunks[(cx, cy)] = chunk

    def get_chunks_around(self, entity):
        cx = int(entity.x // (CHUNK_SIZE * BLOCK_SIZE))
        cy = int(entity.y // (CHUNK_SIZE * BLOCK_SIZE))
        chunks = []
        for x in range(cx - RENDER_DISTANCE, cx + RENDER_DISTANCE):
            for y in range(cy - RENDER_DISTANCE, cy + RENDER_DISTANCE):
                if (x, y) in self.chunks:
                    chunks.append(self.chunks[(x, y)])
        return chunks

    def get_block(self, x, y):
        cx = x // CHUNK_SIZE
        cy = y // CHUNK_SIZE
        chunk = self.chunks.get((cx, cy))
        if chunk:
            return chunk.blocks[y % CHUNK_SIZE][x % CHUNK_SIZE]
        return None

    def set_block(self, x, y, block_type):
        cx = x // CHUNK_SIZE
        cy = y // CHUNK_SIZE
        if (cx, cy) not in self.chunks:
            self.generate_chunk(cx, cy)
        chunk = self.chunks[(cx, cy)]
        chunk.blocks[y % CHUNK_SIZE][x % CHUNK_SIZE] = block_type
        chunk.modified = True

    def update_fluid(self):
        for chunk in self.chunks.values():
            for y in range(CHUNK_SIZE):
                for x in range(CHUNK_SIZE):
                    wx = chunk.cx * CHUNK_SIZE + x
                    wy = chunk.cy * CHUNK_SIZE + y
                    block_type = self.get_block(wx, wy)
                    if block_type == "water":
                        # 向下流动
                        if self.get_block(wx, wy + 1) == "air":
                            self.set_block(wx, wy + 1, "water")
                            self.set_block(wx, wy, "air")
                        # 水平流动
                        elif random.random() < 0.5:
                            if self.get_block(wx + 1, wy) == "air":
                                self.set_block(wx + 1, wy, "water")
                                self.set_block(wx, wy, "air")
                            elif self.get_block(wx - 1, wy) == "air":
                                self.set_block(wx - 1, wy, "water")
                                self.set_block(wx, wy, "air")

    def update_time(self):
        self.time = (self.time + 1) % DAY_LENGTH

    def get_sky_color(self):
        if self.time < SUNRISE_TIME:
            return SKY_COLOR_NIGHT
        elif self.time < SUNSET_TIME:
            # 线性插值从夜晚到白天
            t = (self.time - SUNRISE_TIME) / (SUNSET_TIME - SUNRISE_TIME)
            r = int(SKY_COLOR_NIGHT[0] + (SKY_COLOR_DAY[0] - SKY_COLOR_NIGHT[0]) * t)
            g = int(SKY_COLOR_NIGHT[1] + (SKY_COLOR_DAY[1] - SKY_COLOR_NIGHT[1]) * t)
            b = int(SKY_COLOR_NIGHT[2] + (SKY_COLOR_DAY[2] - SKY_COLOR_NIGHT[2]) * t)
            return (r, g, b)
        else:
            # 线性插值从白天到夜晚
            t = (self.time - SUNSET_TIME) / (DAY_LENGTH - SUNSET_TIME)
            r = int(SKY_COLOR_DAY[0] + (SKY_COLOR_NIGHT[0] - SKY_COLOR_DAY[0]) * t)
            g = int(SKY_COLOR_DAY[1] + (SKY_COLOR_NIGHT[1] - SKY_COLOR_DAY[1]) * t)
            b = int(SKY_COLOR_DAY[2] + (SKY_COLOR_NIGHT[2] - SKY_COLOR_DAY[2]) * t)
            return (r, g, b)

# 物品栏类
class Inventory:
    def __init__(self):
        self.slots = [
            {"type": "grass", "count": 64},
            {"type": "dirt", "count": 64},
            {"type": "stone", "count": 64},
            {"type": "sand", "count": 64},
            {"type": "log", "count": 32},
            {"type": "leaves", "count": 32}
        ]
        self.selected = 0

    def draw(self, surface):
        slot_size = 50
        for i in range(len(self.slots)):
            x = 100 + i * (slot_size + 5)
            color = (200, 200, 200) if i != self.selected else (255, 255, 0)
            pygame.draw.rect(surface, color, (x, HEIGHT - 60, slot_size, slot_size), 2)
            if self.slots[i]["count"] > 0:
                text = pygame.font.SysFont("Arial", 18).render(
                    f"{self.slots[i]['type']} ({self.slots[i]['count']})", True, (255, 255, 255))
                surface.blit(text, (x + 5, HEIGHT - 55))

# 游戏主循环
def main():
    pygame.display.set_caption("Minecraft Clone")
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()

    world = World()
    player = Player(WIDTH // 2, HEIGHT // 2, BLOCK_SIZE)

    running = True
    while running:
        dt = clock.tick(FPS) / 1000

        # 处理输入
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                # 获取点击的方块坐标
                mx, my = pygame.mouse.get_pos()
                bx = (mx + player.x - WIDTH // 2) // BLOCK_SIZE
                by = (my + player.y - HEIGHT // 2) // BLOCK_SIZE

                if event.button == 1:  # 左键破坏
                    world.set_block(bx, by, "air")
                elif event.button == 3:  # 右键放置
                    item = player.inventory.slots[player.inventory.selected]
                    if item["count"] > 0:
                        world.set_block(bx, by, item["type"])
                        item["count"] -= 1

        # 更新游戏状态
        player.update(world)
        world.update_fluid()
        world.update_time()

        # 渲染
        sky_color = world.get_sky_color()
        screen.fill(sky_color)

        # 计算视口偏移
        offset_x = WIDTH // 2 - player.x
        offset_y = HEIGHT // 2 - player.y

        # 渲染区块
        for chunk in world.get_chunks_around(player):
            for y in range(CHUNK_SIZE):
                for x in range(CHUNK_SIZE):
                    block_type = chunk.blocks[y][x]
                    if block_type and block_type != "air":
                        bx = chunk.cx * CHUNK_SIZE + x
                        by = chunk.cy * CHUNK_SIZE + y
                        screen.blit(
                            world.blocks[block_type].texture,
                            (bx * BLOCK_SIZE + offset_x, by * BLOCK_SIZE + offset_y)
                        )

        # 渲染玩家
        pygame.draw.rect(screen, (255, 255, 255),
                         (WIDTH // 2 - BLOCK_SIZE // 2, HEIGHT // 2 - BLOCK_SIZE // 2, BLOCK_SIZE, BLOCK_SIZE))

        # 渲染物品栏
        player.inventory.draw(screen)

        # 渲染准星
        pygame.draw.line(screen, WHITE, (WIDTH // 2 - 10, HEIGHT // 2), (WIDTH // 2 + 10, HEIGHT // 2), 2)
        pygame.draw.line(screen, WHITE, (WIDTH // 2, HEIGHT // 2 - 10), (WIDTH // 2, HEIGHT // 2 + 10), 2)

        # 方块高亮
        mx, my = pygame.mouse.get_pos()
        bx = (mx + player.x - WIDTH // 2) // BLOCK_SIZE
        by = (my + player.y - HEIGHT // 2) // BLOCK_SIZE
        block_type = world.get_block(bx, by)
        if block_type and block_type != "air":
            highlight_x = bx * BLOCK_SIZE + offset_x
            highlight_y = by * BLOCK_SIZE + offset_y
            pygame.draw.rect(screen, WHITE, (highlight_x, highlight_y, BLOCK_SIZE, BLOCK_SIZE), 2)

        pygame.display.flip()

if __name__ == "__main__":
    main()
