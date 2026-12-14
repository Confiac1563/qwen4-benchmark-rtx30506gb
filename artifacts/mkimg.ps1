
Add-Type -AssemblyName System.Drawing
$bmp = New-Object System.Drawing.Bitmap 900,520
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.Clear([System.Drawing.Color]::White)
$fontT = New-Object System.Drawing.Font "Consolas",20
$fontS = New-Object System.Drawing.Font "Consolas",16
$br = [System.Drawing.Brushes]::Black
$g.DrawString("INVOICE #A-7741", $fontT, $br, 30, 20)
$g.DrawString("Customer: Nguyen Van Minh", $fontS, $br, 30, 70)
$g.DrawString("Date: 2026-11-09   Currency: USD", $fontS, $br, 30, 100)
$g.DrawString("-------------------------------------", $fontS, $br, 30, 135)
$g.DrawString("SKU-11   qty 3   x 12.50  = 37.50", $fontS, $br, 30, 165)
$g.DrawString("SKU-42   qty 1   x 99.99  = 99.99", $fontS, $br, 30, 195)
$g.DrawString("SKU-08   qty 5   x  4.20  = 21.00", $fontS, $br, 30, 225)
$g.DrawString("-------------------------------------", $fontS, $br, 30, 255)
$g.DrawString("Subtotal: 158.49", $fontS, $br, 30, 285)
$g.DrawString("Tax (8%): 12.68", $fontS, $br, 30, 315)
$g.DrawString("TOTAL: 171.17", $fontT, $br, 30, 350)
$g.DrawString("def f(x): return x*2  # note: bug", $fontS, $br, 30, 410)
$g.DrawString("Status: PAID  |  Ref: 9F2C-88AB", $fontS, $br, 30, 450)
$bmp.Save("C:\Users\Admin\AppData\Local\Temp\opencode\bench\invoice.png", [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output "saved"
