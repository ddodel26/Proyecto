# Lanza la tanda diaria de la etapa 3b con Claude Code en modo no interactivo.
# Lo ejecuta la tarea programada "Portfolio - tandas 3b" (ver docs/plan_3b.md).
#
# Uso manual:  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\tanda_diaria.ps1

$ErrorActionPreference = "Stop"
$NombreTarea = "Portfolio - tandas 3b"
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz

$Python = Join-Path $Raiz ".venv\Scripts\python.exe"
$Claude = Join-Path $env:USERPROFILE ".local\bin\claude.exe"
$Logs = Join-Path $Raiz "logs"
New-Item -ItemType Directory -Force $Logs | Out-Null
$Log = Join-Path $Logs ("tanda_{0:yyyy-MM-dd_HHmm}.log" -f (Get-Date))

function Write-Log($texto) {
    "[{0:HH:mm:ss}] {1}" -f (Get-Date), $texto | Out-File -Append -Encoding utf8 $Log
}

function Disable-Tanda {
    # Se desactiva (no se borra) para que quede el historial en el Programador de tareas.
    Disable-ScheduledTask -TaskName $NombreTarea | Out-Null
    Write-Log "Plan de 4 días completo: tarea desactivada."
}

function Test-PlanCompleto {
    # Hacen falta los 4 resúmenes y no solo el del día 4: un día con preguntas
    # fallidas queda abierto mientras la tanda sigue con los siguientes
    # (regla 7 de docs/plan_3b.md), así que el día 4 puede cerrarse antes.
    foreach ($n in 1..4) {
        if (-not (Test-Path (Join-Path $Raiz "docs\corridas\resumen_dia_$n.md"))) { return $false }
    }
    return $true
}

# 1. ¿Ya terminó el plan? Entonces no hay nada que hacer.
if (Test-PlanCompleto) {
    Disable-Tanda
    exit 0
}

# Los scripts imprimen tildes y símbolos: sin esto, Python en Windows usa la
# página de códigos de la consola y se cae con UnicodeEncodeError.
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

# 2. ¿Queda cuota de Gemini? Si no, no tiene sentido gastar una sesión de Claude.
$quedan = & $Python -c "import sys; sys.path.insert(0, 'src'); import cuota, agente, os; from dotenv import load_dotenv; load_dotenv(); print(cuota.restantes(os.getenv('GEMINI_MODEL') or agente.MODELO_POR_DEFECTO))"
Write-Log "Cuota de Gemini restante según el registro local: $quedan"
if ([int]$quedan -eq 0) {
    Write-Log "Sin cuota: no se lanza la tanda."
    exit 0
}

# 3. La tanda. dontAsk: todo lo que no esté en allowedTools se rechaza solo,
#    sin quedarse esperando una respuesta que nadie va a dar.
$Instruccion = "Continuá con el siguiente día pendiente del plan de tandas de la etapa 3b. " +
               "Al terminar, escribí el resumen del día en docs/corridas/resumen_dia_N.md y hacé commit y push."
$Contexto = "Estás en modo automático, sin nadie que responda. El plan y sus reglas están en docs/plan_3b.md: leelo primero y seguilo."

$Permitidos = @(
    "Read", "Glob", "Grep",
    # Correcciones: solo el system prompt y las descripciones de la capa.
    "Edit(src/agente.py)", "Edit(semantica/capa_semantica.yaml)",
    # Resúmenes, corridas y decisiones.
    "Edit(docs/**)", "Write(docs/**)",
    "Bash(.venv/Scripts/python.exe src/correr_preguntas.py:*)",
    "Bash(.venv/Scripts/python.exe src/agente.py:*)",
    "Bash(git status)", "Bash(git diff:*)", "Bash(git log:*)",
    "Bash(git add:*)", "Bash(git commit:*)",
    "Bash(git push)"  # exacto: sin argumentos, así no hay --force posible
)
$Prohibidos = @(
    # Las reglas de denegación ganan sobre las de permiso.
    "Read(.env)", "Edit(.env)", "Write(.env)",
    # Las expectativas no se tocan en modo automático (regla 5 del plan).
    "Edit(docs/respuestas_esperadas/**)", "Write(docs/respuestas_esperadas/**)",
    "Edit(docs/preguntas_trampa.md)", "Write(docs/preguntas_trampa.md)",
    "Edit(docs/preguntas.md)", "Write(docs/preguntas.md)",
    "Edit(CLAUDE.md)", "Edit(.gitignore)", "Edit(data/**)", "Edit(sql/**)",
    "Bash(git push --force:*)", "Bash(git push -f:*)", "Bash(git reset:*)", "Bash(rm:*)",
    "PowerShell", "WebFetch", "WebSearch"
)

# En PowerShell 5.1, con "Stop", cualquier línea que claude escriba en stderr
# se vuelve un error que corta el script: acá se registra y se sigue.
$ErrorActionPreference = "Continue"
Write-Log "Lanzando claude -p"
& $Claude -p $Instruccion --append-system-prompt $Contexto `
    --permission-mode dontAsk --allowedTools $Permitidos --disallowedTools $Prohibidos `
    2>&1 | ForEach-Object { "$_" } | Out-File -Append -Encoding utf8 $Log
Write-Log "claude terminó con código $LASTEXITCODE"

# 4. Si con esta tanda se completó el plan, la tarea se desactiva sola.
if (Test-PlanCompleto) {
    Disable-Tanda
}
