# Builds the Fog Watch demo video from real app screenshots, real command output,
# and Windows speech-synthesis narration. Run from the fog-mode folder.
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Speech

$root = $PSScriptRoot
$frames = Join-Path $root "frames"
$work = Join-Path $root "work"
New-Item -ItemType Directory -Force -Path $work | Out-Null

$W = 1920; $H = 1080
$bg = [System.Drawing.Color]::FromArgb(11, 18, 24)
$text = [System.Drawing.Color]::FromArgb(232, 238, 244)
$muted = [System.Drawing.Color]::FromArgb(143, 163, 184)
$accent = [System.Drawing.Color]::FromArgb(125, 211, 252)
$teal = [System.Drawing.Color]::FromArgb(94, 234, 212)
$risk = [System.Drawing.Color]::FromArgb(251, 113, 133)
$card = [System.Drawing.Color]::FromArgb(18, 29, 39)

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
$slides += Text-Slide "s01_hook" "Winter fog can make you miss the train." @(
    "Weather apps show the city forecast, not the visibility where you actually leave from.",
    "Fog Watch checks the place you travel from, every fifteen minutes."
)
$slides += Text-Slide "s02_product" "Fog Watch" @(
    "Save the places you leave from. Set the visibility limit you can accept.",
    "See the next six hours at a glance. Get an email only when fog risk starts or clears."
)
$slides += Image-Slide "s03_desktop" (Join-Path $frames "02_desktop_full.png") "Live app on real Open-Meteo forecast data. Red bars are hours below the limit."
$slides += Image-Slide "s04_mobile" (Join-Path $frames "03_mobile.png") "Same page on a phone. Viewing is public; changing watch points needs the admin key."
$slides += Text-Slide "s05_architecture" "Architecture: serverless, event-driven" @(
    "API Gateway + Lambda serve the page and the JSON API.",
    "EventBridge runs a checker Lambda every 15 minutes; it fetches each forecast from Open-Meteo.",
    "DynamoDB stores watch points and the six-hour timeline. SNS emails alerts only on state change.",
    "Defined in one AWS SAM template: template.yaml."
)
$slides += Text-Slide "s06_sam" "AWS SAM CLI: validate and build (real output)" @(
    "sam validate  ->  template.yaml is a valid SAM Template",
    "sam build --no-use-container  ->  Build Succeeded (ApiFunction, CheckerFunction, python3.13)",
    "Local run: tools/local_server.py runs the same handlers; forecasts are live, SNS prints locally.",
    "Not deployed: the AWS account cannot use the required services yet."
)
$slides += Text-Slide "s07_tests" "Tests" @(
    "python -m unittest discover -s tests  ->  Ran 34 tests ... OK",
    "Covers input validation, fog thresholds, no-data handling, forecast parsing, admin checks."
)
$slides += Text-Slide "s08_close" "Limits and next steps" @(
    "Forecasts can be wrong. Single-owner demo, no sign-in yet.",
    "Next: Cognito sign-in, per-user alert addresses, live train status.",
    "Fog Watch: know the visibility before you leave."
)

$script = @(
    "Winter fog can turn a short commute into a missed train. Weather apps mostly show the city forecast, not the visibility where you actually leave from.",
    "This is Fog Watch. Save the places you leave from, set the visibility limit you can accept, and see the next six hours at a glance. You only get an email when fog risk starts or clears.",
    "Here is the live app, running on real forecast data from Open-Meteo. Delhi's lowest visibility in the next six hours is five and a half kilometres, below its six-kilometre limit, so it shows fog risk. Each bar is one forecast hour. Red bars are below the limit.",
    "The same page works on a phone. Anyone can view the watch points. Changing them needs the admin key, so the public cannot fill the list.",
    "On AWS, API Gateway and a Lambda function serve the page and the API. A second Lambda runs every fifteen minutes from EventBridge, fetches each forecast, and stores the timeline in DynamoDB. SNS sends an email only when fog risk changes. All of it is defined in one SAM template.",
    "We used the AWS SAM CLI to validate the template and build both functions. The output on screen is from our actual run. The stack is not deployed to our AWS account yet, because the services are not activated there.",
    "The test suite has thirty-four unit tests. They cover input validation, fog thresholds, missing data, forecast parsing and the admin checks. All of them pass.",
    "Known limits: forecasts can be wrong, this is a single-owner demo, and there is no sign-in yet. The next steps are Cognito sign-in, per-user alert addresses and live train status. Fog Watch. Know the visibility before you leave."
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
$final = Join-Path $root "FogWatch-demo.mp4"
& $ffmpeg -y -loglevel error -f concat -safe 0 -i $list -c copy $final
& $ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 $final
