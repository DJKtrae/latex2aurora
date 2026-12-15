param(
    [switch]$NoMcp,
    [switch]$InstallWingetDeps,
    [switch]$InstallSkill,
    [switch]$RegisterClaudeMcp
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoDir = (Resolve-Path (Join-Path $ScriptDir "..")).Path

$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    Write-Error "python not found in PATH. Please install Python 3.11+ first."
    exit 1
}

& python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else f'Python >= 3.11 required, found {sys.version.split()[0]}')"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

if ($InstallWingetDeps) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Error "winget not found. Install Pandoc, Inkscape, Strawberry Perl, and TinyTeX/MiKTeX manually."
        exit 1
    }
    Write-Host "== Installing Pandoc, Inkscape, and Strawberry Perl via winget =="
    winget install --exact --id JohnMacFarlane.Pandoc
    winget install --exact --id Inkscape.Inkscape
    winget install --exact --id StrawberryPerl.StrawberryPerl
    Write-Host "Note: also install TinyTeX or MiKTeX for pdflatex + pdfcrop."
}

$Suffix = if ($NoMcp) { "" } else { "[mcp]" }
$InstallSpec = "${RepoDir}${Suffix}"

Write-Host "== Installing latex2aurora ($InstallSpec) =="
& python -m pip install -e $InstallSpec
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

if ($InstallSkill) {
    Write-Host ""
    Write-Host "== Installing AI Skill into .agents\skills and .claude\skills =="
    New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
    Copy-Item -Recurse -Force "$RepoDir\skills\latex2aurora" "$HOME\.agents\skills\latex2aurora"
    New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
    Copy-Item -Recurse -Force "$RepoDir\skills\latex2aurora" "$HOME\.claude\skills\latex2aurora"
    Write-Host "Copied skill to $HOME\.agents\skills\latex2aurora and $HOME\.claude\skills\latex2aurora"
}

if ($RegisterClaudeMcp) {
    Write-Host ""
    Write-Host "== Registering latex2aurora-mcp in Claude Code =="
    if (Get-Command claude -ErrorAction SilentlyContinue) {
        & claude mcp add latex2aurora -- latex2aurora-mcp
    } else {
        Write-Host "Note: 'claude' CLI not found in PATH; register latex2aurora-mcp in your client config manually."
    }
}

if ((-not $InstallSkill) -or (-not $RegisterClaudeMcp)) {
    Write-Host ""
    Write-Host "== MCP setup (Claude Code / .mcp.json) =="
    Write-Host "Claude Code CLI:"
    Write-Host "  claude mcp add latex2aurora -- latex2aurora-mcp"
    Write-Host ""
    Write-Host "Or .mcp.json:"
    Write-Host '{'
    Write-Host '  "mcpServers": {'
    Write-Host '    "latex2aurora": {'
    Write-Host '      "command": "latex2aurora-mcp"'
    Write-Host '    }'
    Write-Host '  }'
    Write-Host '}'

    if (-not $InstallSkill) {
        Write-Host ""
        Write-Host "== Optional: install accompanying AI Skill =="
        Write-Host "  New-Item -ItemType Directory -Force `"`$HOME\.agents\skills`" | Out-Null"
        Write-Host "  Copy-Item -Recurse -Force `"$RepoDir\skills\latex2aurora`" `"`$HOME\.agents\skills\latex2aurora`""
        Write-Host "  New-Item -ItemType Directory -Force `"`$HOME\.claude\skills`" | Out-Null"
        Write-Host "  Copy-Item -Recurse -Force `"$RepoDir\skills\latex2aurora`" `"`$HOME\.claude\skills\latex2aurora`""
    }
}

Write-Host ""
Write-Host "== Running latex2aurora --doctor =="
& python -m latex2aurora --doctor
