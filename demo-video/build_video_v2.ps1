# Builds the Fog Watch demo video v2 (matches the 62-test build).
# Uses real screenshots of the running local app, real command output, and
# Windows speech-synthesis narration. Writes FogWatch-demo-v2.mp4 and keeps
# the earlier FogWatch-demo.mp4 and its build script untouched.
# Run from the fog-mode folder.
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Speech

$root = $PSScriptRoot
$frames = Join-Path $root "frames"
$work = Join-Path $root "work-v2"
New-Item -ItemType Directory -Force -Path $work | Out-Null

$W = 1920; $H = 1080
$bg = [System.Drawing.Color]::FromArgb(11, 18, 24)
$text = [System.Drawing.Color]::FromArgb(232, 238, 244)
$muted = [System.Drawing.Color]::FromArgb(143, 163, 184)
$accent = [System.Drawing.Color]::FromArgb(125, 211, 252)

function New-Canvas {
    $bmp = New-Object System.Drawing.Bitmap $W, $H
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = "AntiAlias"; $g.TextRenderingHint = "ClearTypeGridFit"
    $g.Clear($bg)
    return @($bmp, $g)
}

function Draw-Text($g, $str, $x, $y, $size, $color, $bold = $false, $width = 1700) {
    $style = if ($bold) { [System.Drawing.FontStyle]::Bold } else { [System.Drawing.FontStyle]::Regular }
    $font = New-Object System.Drawing.Font -ArgumentList @([string]"Segoe UI", [single]$size, [System.Drawing.FontStyle]$style, [System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-Object System.Drawing.SolidBrush $color
    $rect = New-Object System.Drawing.RectangleF $x, $y, $width, 400
    $g.DrawString($str, $font, $brush, $rect)
}

function Save-Slide($bmp, $g, $name) {
    $path = Join-Path $work "$name.png"
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    return $path
}

function Text-Slide($name, $title, $lines) {
    $pair = New-Canvas; $bmp = $pair[0]; $g = $pair[1]
    Draw-Text $g $title 120 140 72 $text $true
    $y = 280
    foreach ($line in $lines) {
        Draw-Text $g $line 120 $y 36 $muted $false 1680
        $y += 70
    }
    return Save-Slide $bmp $g $name
}

function Image-Slide($name, $imagePath, $caption) {
    $pair = New-Canvas; $bmp = $pair[0]; $g = $pair[1]
    $img = [System.Drawing.Image]::FromFile($imagePath)
    $maxH = 860; $maxW = 1760
    $scale = [Math]::Min($maxW / $img.Width, $maxH / $img.Height)
    $dw = [int]($img.Width * $scale); $dh = [int]($img.Height * $scale)
    $x = [int](($W - $dw) / 2); $y = 90
    $g.DrawImage($img, $x, $y, $dw, $dh)
    $img.Dispose()
    Draw-Text $g $caption 120 ($H - 110) 34 $accent $false 1680
    return Save-Slide $bmp $g $name
}

$slides = @()
$slides += Text-Slide "s01_hook" "Fog can cut visibility before you leave." @(
    "Weather apps show a city forecast, not the place you leave from.",
    "Fog Watch checks the forecast for your places, every fifteen minutes."
)
$slides += Text-Slide "s02_product" "Fog Watch: visibility forecasts for the places you leave from" @(
    "Save a place and set the visibility limit you can accept.",
    "One email when fog risk starts, and one when it clears.",
    "A visibility monitor. It does not track trains, buses or traffic."
)
$slides += Image-Slide "s03_desktop" (Join-Path $frames "v2_desktop.png") "Live app, real Open-Meteo forecast. Red bars are hours below the limit."
$slides += Image-Slide "s04_mobile" (Join-Path $frames "v2_mobile.png") "The same page on a phone. Times show your device's time zone, with its name."
$slides += Text-Slide "s05_honest" "Every number is a forecast, not a sensor reading" @(
    "Each card shows when it was checked. Older than 45 minutes, it warns the data may be stale.",
    "Missing forecast data is shown as no data. It is never shown as clear.",
    "Place names and forecasts are public. Coordinates are shown only to the admin."
)
$slides += Text-Slide "s06_reliability" "Alerts are stored before they are sent" @(
    "If the email service fails, the alert is kept and retried on the next run.",
    "A per-place lock stops two overlapping checks from sending the same alert twice.",
    "Known gap: if an email is accepted but the database write then fails, it can be sent again."
)
$slides += Text-Slide "s07_architecture" "Architecture: serverless and event-driven" @(
    "API Gateway and Lambda serve the page and the JSON API.",
    "EventBridge runs a checker Lambda every 15 minutes. It reads each forecast from Open-Meteo.",
    "DynamoDB stores the places and their timelines. SNS sends the email.",
    "All of it is defined in one AWS SAM template."
)
$slides += Text-Slide "s08_verified" "What was run, with real output" @(
    "sam validate --lint  ->  template.yaml is a valid SAM Template",
    "sam build --no-use-container  ->  Build Succeeded",
    "python -m unittest discover -s tests  ->  Ran 62 tests ... OK",
    "62 tests: 34 validation and logic, 16 checker workflow, 12 product checks."
)
$slides += Text-Slide "s09_not_deployed" "Not deployed to AWS yet" @(
    "Our AWS account is blocked by organisation restrictions, so nothing is live.",
    "The local run uses an in-memory table. Alerts print to the console. No email is sent.",
    "Next steps: deploy when access is available, then test the live API and the email.",
    "Fog Watch. Know the visibility before you leave."
)

$script = @(
    "Fog can cut visibility before you leave. Weather apps show a city forecast, not the place you leave from. Fog Watch checks the forecast for your places every fifteen minutes.",
    "Save a place and set the visibility limit you can accept. You get one email when fog risk starts, and one when it clears. It is a visibility monitor. It does not track trains, buses or traffic.",
    "This is the live app, on real forecast data. Delhi's lowest forecast visibility in the next six hours is four point seven kilometres, under its six-kilometre limit, so it shows fog risk. Jaipur is clear. Red bars are hours below the limit.",
    "The same page works on a phone. The times show your device's time zone, with its name.",
    "Every number is a forecast, not a sensor reading. Each card shows when it was checked, and warns when the data is older than forty-five minutes. Missing data is never shown as clear. Place names are public. Coordinates are shown only to the admin.",
    "Alerts are stored before they are sent. If the email service fails, the alert is kept and retried. A per-place lock stops two overlapping checks from sending the same alert twice. One known gap: if an email is accepted but the database write then fails, it can be sent again.",
    "API Gateway and Lambda serve the page and the API. EventBridge runs a checker every fifteen minutes, reads each forecast, and stores the results in DynamoDB. SNS sends the email. All of it is defined in one SAM template.",
    "We ran the SAM validator with the linter, and the build. The template is valid and the build succeeded. The test suite runs sixty-two tests, and all of them pass.",
    "The stack is not deployed to AWS yet, because our account is blocked by organisation restrictions. The local run uses an in-memory table, and alerts print to the console. Nothing here is a live cloud service. Fog Watch. Know the visibility before you leave."
)

$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice.SelectVoice("Microsoft Zira Desktop")
$voice.Rate = 0
$segments = @()
for ($i = 0; $i -lt $slides.Count; $i++) {
    $wav = Join-Path $work ("n{0:D2}.wav" -f ($i + 1))
    $voice.SetOutputToWaveFile($wav)
    $voice.Speak($script[$i])
    $voice.SetOutputToNull()
    $segments += $wav
}
$voice.Dispose()

$ffmpeg = (Get-Command ffmpeg).Source
$ffprobe = (Get-Command ffprobe).Source
$clips = @()
for ($i = 0; $i -lt $slides.Count; $i++) {
    $dur = [double](& $ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 $segments[$i]) + 0.6
    $clip = Join-Path $work ("c{0:D2}.mp4" -f ($i + 1))
    & $ffmpeg -y -loglevel error -loop 1 -i $slides[$i] -i $segments[$i] -c:v libx264 -tune stillimage -r 30 -pix_fmt yuv420p -c:a aac -b:a 160k -t $dur -af "apad" -shortest $clip
    $clips += $clip
}
$list = Join-Path $work "list.txt"
($clips | ForEach-Object { "file '" + ($_ -replace '\\', '/') + "'" }) | Set-Content -Path $list -Encoding ascii
$final = Join-Path $root "FogWatch-demo-v2.mp4"
& $ffmpeg -y -loglevel error -f concat -safe 0 -i $list -c copy $final
& $ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 $final
