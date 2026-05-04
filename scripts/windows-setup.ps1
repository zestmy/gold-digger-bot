# Gold Digger Bot - Windows VPS Setup Script
# Run this script in PowerShell as Administrator

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Gold Digger Bot - Windows Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Configuration
$BotPath = "C:\GoldDigger"
$RepoUrl = "https://github.com/zestmy/gold-digger-bot.git"

# 1. Create directory structure
Write-Host "[1/7] Creating directory structure..." -ForegroundColor Yellow
New-Item -ItemType Directory -Force -Path $BotPath | Out-Null
New-Item -ItemType Directory -Force -Path "$BotPath\logs" | Out-Null
Write-Host "  Created: $BotPath" -ForegroundColor Green

# 2. Check if Python is installed
Write-Host "[2/7] Checking Python installation..." -ForegroundColor Yellow
$pythonVersion = python --version 2>&1
if ($pythonVersion -match "Python 3") {
    Write-Host "  Python found: $pythonVersion" -ForegroundColor Green
} else {
    Write-Host "  Python not found. Installing..." -ForegroundColor Red
    Write-Host "  Please install Python 3.11+ from https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "  Make sure to check 'Add Python to PATH' during installation!" -ForegroundColor Yellow
    Start-Process "https://www.python.org/downloads/"
    Read-Host "Press Enter after installing Python..."
}

# 3. Check if Git is installed
Write-Host "[3/7] Checking Git installation..." -ForegroundColor Yellow
$gitVersion = git --version 2>&1
if ($gitVersion -match "git version") {
    Write-Host "  Git found: $gitVersion" -ForegroundColor Green
} else {
    Write-Host "  Git not found. Installing..." -ForegroundColor Red
    Write-Host "  Please install Git from https://git-scm.com/download/win" -ForegroundColor Yellow
    Start-Process "https://git-scm.com/download/win"
    Read-Host "Press Enter after installing Git..."
}

# 4. Clone repository
Write-Host "[4/7] Cloning repository..." -ForegroundColor Yellow
Set-Location $BotPath
if (Test-Path "$BotPath\bot") {
    Write-Host "  Repository already exists. Pulling latest..." -ForegroundColor Yellow
    Set-Location "$BotPath\bot"
    git pull
} else {
    git clone $RepoUrl bot
    Set-Location "$BotPath\bot"
}
Write-Host "  Repository cloned to: $BotPath\bot" -ForegroundColor Green

# 5. Create virtual environment
Write-Host "[5/7] Creating Python virtual environment..." -ForegroundColor Yellow
python -m venv venv
Write-Host "  Virtual environment created" -ForegroundColor Green

# 6. Install dependencies
Write-Host "[6/7] Installing Python dependencies..." -ForegroundColor Yellow
& "$BotPath\bot\venv\Scripts\pip.exe" install -r requirements.txt
Write-Host "  Dependencies installed" -ForegroundColor Green

# 7. Create startup script
Write-Host "[7/7] Creating startup script..." -ForegroundColor Yellow
$startupScript = @"
@echo off
cd /d C:\GoldDigger\bot
call venv\Scripts\activate
python run.py
pause
"@
$startupScript | Out-File -FilePath "$BotPath\start-bot.bat" -Encoding ASCII
Write-Host "  Created: $BotPath\start-bot.bat" -ForegroundColor Green

# Summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Setup Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Edit $BotPath\bot\.env with your MT5 credentials" -ForegroundColor White
Write-Host "2. Install MetaTrader 5 from your broker (Octa)" -ForegroundColor White
Write-Host "3. Login to MT5 and enable 'Allow Algo Trading'" -ForegroundColor White
Write-Host "4. Run $BotPath\start-bot.bat to start the bot" -ForegroundColor White
Write-Host ""
Write-Host "Test commands:" -ForegroundColor Yellow
Write-Host "  cd $BotPath\bot" -ForegroundColor Gray
Write-Host "  venv\Scripts\activate" -ForegroundColor Gray
Write-Host "  python run.py --check     # Check configuration" -ForegroundColor Gray
Write-Host "  python run.py --test-db   # Test database connection" -ForegroundColor Gray
Write-Host "  python run.py --demo      # Run in demo mode" -ForegroundColor Gray
Write-Host ""
