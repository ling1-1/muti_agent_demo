// 贪吃蛇游戏 - 完整实现
// 项目：测试8 - 一天内完成的贪吃蛇小游戏

// 游戏常量
const GRID_SIZE = 20;
const CANVAS_WIDTH = 400;
const CANVAS_HEIGHT = 400;
const GRID_WIDTH = CANVAS_WIDTH / GRID_SIZE;
const GRID_HEIGHT = CANVAS_HEIGHT / GRID_SIZE;
const INITIAL_SPEED = 150; // 初始速度（毫秒）
const SPEED_DECREMENT = 10; // 每得50分速度减少（游戏变快）
const MIN_SPEED = 50; // 最小速度（最快）
const FOOD_SCORE = 10; // 每个食物的分数

// 游戏状态
let gameState = {
    score: 0,
    highScore: localStorage.getItem('snakeHighScore') || 0,
    isGameOver: false,
    isPaused: true,
    direction: 'RIGHT',
    nextDirection: 'RIGHT',
    speed: INITIAL_SPEED,
    gameLoopId: null
};

// 蛇和食物
let snake = [];
let food = {};

// DOM元素
const canvas = document.getElementById('game-canvas');
const ctx = canvas.getContext('2d');
const scoreElement = document.getElementById('score');
const highScoreElement = document.getElementById('high-score');
const lengthElement = document.getElementById('length');
const finalScoreElement = document.getElementById('final-score');
const gameOverElement = document.getElementById('game-over');
const startBtn = document.getElementById('start-btn');
const pauseBtn = document.getElementById('pause-btn');
const restartBtn = document.getElementById('restart-btn');
const playAgainBtn = document.getElementById('play-again-btn');

// 初始化游戏
function initGame() {
    // 初始化蛇（3节长度）
    snake = [
        { x: 10, y: 10 }, // 蛇头
        { x: 9, y: 10 },  // 身体
        { x: 8, y: 10 }   // 尾部
    ];
    
    // 生成第一个食物
    generateFood();
    
    // 重置游戏状态
    gameState.score = 0;
    gameState.isGameOver = false;
    gameState.isPaused = true;
    gameState.direction = 'RIGHT';
    gameState.nextDirection = 'RIGHT';
    gameState.speed = INITIAL_SPEED;
    
    // 清除之前的游戏循环
    if (gameState.gameLoopId) {
        clearInterval(gameState.gameLoopId);
        gameState.gameLoopId = null;
    }
    
    // 更新UI
    updateScore();
    gameOverElement.classList.add('hidden');
    startBtn.disabled = false;
    pauseBtn.disabled = true;
    pauseBtn.innerHTML = '<i class="fas fa-pause"></i> 暂停';
    startBtn.innerHTML = '<i class="fas fa-play"></i> 开始游戏';
    
    // 绘制初始状态
    draw();
}

// 生成食物
function generateFood() {
    let newFood;
    let foodOnSnake;
    
    do {
        foodOnSnake = false;
        newFood = {
            x: Math.floor(Math.random() * GRID_WIDTH),
            y: Math.floor(Math.random() * GRID_HEIGHT)
        };
        
        // 检查食物是否生成在蛇身上
        for (let segment of snake) {
            if (segment.x === newFood.x && segment.y === newFood.y) {
                foodOnSnake = true;
                break;
            }
        }
    } while (foodOnSnake);
    
    food = newFood;
}

// 移动蛇
function moveSnake() {
    if (gameState.isGameOver || gameState.isPaused) return;
    
    // 更新方向
    gameState.direction = gameState.nextDirection;
    
    // 创建新的蛇头
    const head = { ...snake[0] };
    
    // 根据方向移动蛇头
    switch (gameState.direction) {
        case 'UP':
            head.y -= 1;
            break;
        case 'DOWN':
            head.y += 1;
            break;
        case 'LEFT':
            head.x -= 1;
            break;
        case 'RIGHT':
            head.x += 1;
            break;
    }
    
    // 检查碰撞
    if (checkCollision(head)) {
        gameOver();
        return;
    }
    
    // 添加新的蛇头
    snake.unshift(head);
    
    // 检查是否吃到食物
    if (head.x === food.x && head.y === food.y) {
        // 增加分数
        gameState.score += FOOD_SCORE;
        
        // 每得50分增加速度
        if (gameState.score % 50 === 0 && gameState.speed > MIN_SPEED) {
            gameState.speed = Math.max(MIN_SPEED, gameState.speed - SPEED_DECREMENT);
            
            // 重新设置游戏循环以应用新速度
            clearInterval(gameState.gameLoopId);
            gameState.gameLoopId = setInterval(gameLoop, gameState.speed);
        }
        
        // 更新UI
        updateScore();
        updateSnakeLength();
        
        // 生成新食物
        generateFood();
    } else {
        // 移除尾部
        snake.pop();
        updateSnakeLength();
    }
    
    // 绘制更新后的游戏状态
    draw();
}

// 检查碰撞
function checkCollision(head) {
    // 检查墙壁碰撞
    if (head.x < 0 || head.x >= GRID_WIDTH || head.y < 0 || head.y >= GRID_HEIGHT) {
        return true;
    }
    
    // 检查自身碰撞（跳过第一个元素，因为那是新的蛇头）
    for (let i = 1; i < snake.length; i++) {
        if (snake[i].x === head.x && snake[i].y === head.y) {
            return true;
        }
    }
    
    return false;
}

// 游戏结束
function gameOver() {
    gameState.isGameOver = true;
    clearInterval(gameState.gameLoopId);
    gameState.gameLoopId = null;
    
    // 更新最高分
    if (gameState.score > gameState.highScore) {
        gameState.highScore = gameState.score;
        localStorage.setItem('snakeHighScore', gameState.highScore);
        highScoreElement.textContent = gameState.highScore;
    }
    
    // 显示游戏结束界面
    finalScoreElement.textContent = gameState.score;
    gameOverElement.classList.remove('hidden');
    
    // 更新按钮状态
    pauseBtn.disabled = true;
    startBtn.disabled = true;
}

// 绘制游戏
function draw() {
    // 清空画布
    ctx.fillStyle = '#0d1b2a';
    ctx.fillRect(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT);
    
    // 绘制网格线（可选）
    drawGrid();
    
    // 绘制蛇
    snake.forEach((segment, index) => {
        // 蛇头
        if (index === 0) {
            ctx.fillStyle = '#4cc9f0';
        } else {
            // 蛇身体
            ctx.fillStyle = '#2d9cdb';
        }
        
        ctx.fillRect(
            segment.x * GRID_SIZE,
            segment.y * GRID_SIZE,
            GRID_SIZE - 1,
            GRID_SIZE - 1
        );
        
        // 添加边框
        ctx.strokeStyle = '#1a5276';
        ctx.lineWidth = 1;
        ctx.strokeRect(
            segment.x * GRID_SIZE,
            segment.y * GRID_SIZE,
            GRID_SIZE - 1,
            GRID_SIZE - 1
        );
        
        // 绘制蛇眼睛（如果是蛇头）
        if (index === 0) {
            drawSnakeEyes(segment);
        }
    });
    
    // 绘制食物
    ctx.fillStyle = '#f72585';
    ctx.beginPath();
    ctx.arc(
        food.x * GRID_SIZE + GRID_SIZE / 2,
        food.y * GRID_SIZE + GRID_SIZE / 2,
        GRID_SIZE / 2 - 1,
        0,
        Math.PI * 2
    );
    ctx.fill();
    
    // 食物高光效果
    ctx.fillStyle = '#ff6b9d';
    ctx.beginPath();
    ctx.arc(
        food.x * GRID_SIZE + GRID_SIZE / 3,
        food.y * GRID_SIZE + GRID_SIZE / 3,
        GRID_SIZE / 6,
        0,
        Math.PI * 2
    );
    ctx.fill();
}

// 绘制网格线
function drawGrid() {
    ctx.strokeStyle = '#1e3a5f';
    ctx.lineWidth = 0.5;
    
    // 垂直线
    for (let x = 0; x <= CANVAS_WIDTH; x += GRID_SIZE) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, CANVAS_HEIGHT);
        ctx.stroke();
    }
    
    // 水平线
    for (let y = 0; y <= CANVAS_HEIGHT; y += GRID_SIZE) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(CANVAS_WIDTH, y);
        ctx.stroke();
    }
}

// 绘制蛇眼睛
function drawSnakeEyes(head) {
    const eyeSize = GRID_SIZE / 5;
    const eyeOffset = GRID_SIZE / 3;
    
    // 根据方向确定眼睛位置
    let leftEyeX, leftEyeY, rightEyeX, rightEyeY;
    
    switch (gameState.direction) {
        case 'UP':
            leftEyeX = head.x * GRID_SIZE + eyeOffset;
            leftEyeY = head.y * GRID_SIZE + eyeOffset;
            rightEyeX = head.x * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            rightEyeY = head.y * GRID_SIZE + eyeOffset;
            break;
        case 'DOWN':
            leftEyeX = head.x * GRID_SIZE + eyeOffset;
            leftEyeY = head.y * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            rightEyeX = head.x * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            rightEyeY = head.y * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            break;
        case 'LEFT':
            leftEyeX = head.x * GRID_SIZE + eyeOffset;
            leftEyeY = head.y * GRID_SIZE + eyeOffset;
            rightEyeX = head.x * GRID_SIZE + eyeOffset;
            rightEyeY = head.y * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            break;
        case 'RIGHT':
            leftEyeX = head.x * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            leftEyeY = head.y * GRID_SIZE + eyeOffset;
            rightEyeX = head.x * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            rightEyeY = head.y * GRID_SIZE + GRID_SIZE - eyeOffset - eyeSize;
            break;
    }
    
    // 绘制眼睛
    ctx.fillStyle = '#000';
    ctx.fillRect(leftEyeX, leftEyeY, eyeSize, eyeSize);
    ctx.fillRect(rightEyeX, rightEyeY, eyeSize, eyeSize);
}

// 更新分数显示
function updateScore() {
    scoreElement.textContent = gameState.score;
    highScoreElement.textContent = gameState.highScore;
}

// 更新蛇长度显示
function updateSnakeLength() {
    lengthElement.textContent = snake.length;
}

// 处理键盘输入
function handleKeyPress(e) {
    if (gameState.isGameOver) return;
    
    switch (e.key) {
        case 'ArrowUp':
        case 'w':
        case 'W':
            if (gameState.direction !== 'DOWN') {
                gameState.nextDirection = 'UP';
            }
            break;
        case 'ArrowDown':
        case 's':
        case 'S':
            if (gameState.direction !== 'UP') {
                gameState.nextDirection = 'DOWN';
            }
            break;
        case 'ArrowLeft':
        case 'a':
        case 'A':
            if (gameState.direction !== 'RIGHT') {
                gameState.nextDirection = 'LEFT';
            }
            break;
        case 'ArrowRight':
        case 'd':
        case 'D':
            if (gameState.direction !== 'LEFT') {
                gameState.nextDirection = 'RIGHT';
            }
            break;
        case ' ':
        case 'Spacebar':
            // 空格键暂停/继续
            if (gameState.isPaused && !gameState.isGameOver) {
                startGame();
            } else if (!gameState.isPaused) {
                pauseGame();
            }
            e.preventDefault(); // 防止空格键滚动页面
            break;
        case 'r':
        case 'R':
            // R键重新开始
            initGame();
            break;
    }
}

// 开始游戏
function startGame() {
    if (gameState.isGameOver) return;
    
    gameState.isPaused = false;
    startBtn.disabled = true;
    pauseBtn.disabled = false;
    
    // 如果游戏循环不存在，创建新的
    if (!gameState.gameLoopId) {
        gameState.gameLoopId = setInterval(gameLoop, gameState.speed);
    }
}

// 暂停游戏
function pauseGame() {
    if (gameState.isGameOver) return;
    
    gameState.isPaused = !gameState.isPaused;
    
    if (gameState.isPaused) {
        pauseBtn.innerHTML = '<i class="fas fa-play"></i> 继续';
    } else {
        pauseBtn.innerHTML = '<i class="fas fa-pause"></i> 暂停';
        startGame();
    }
}

// 游戏主循环
function gameLoop() {
    moveSnake();
}

// 设置事件监听器
function setupEventListeners() {
    // 键盘控制
    document.addEventListener('keydown', handleKeyPress);
    
    // 按钮事件
    startBtn.addEventListener('click', () => startGame());
    pauseBtn.addEventListener('click', () => pauseGame());
    restartBtn.addEventListener('click', () => initGame());
    playAgainBtn.addEventListener('click', () => {
        initGame();
        startGame();
    });
}

// 初始化游戏并启动
window.onload = function() {
    initGame();
    setupEventListeners();
    
    // 显示最高分
    highScoreElement.textContent = gameState.highScore;
};
