$ErrorActionPreference = 'Stop'
Set-Location C:\Users\Quant\paideia-push
git pull --ff-only
git add -A
git status --short
git commit -m "Stock the Kyselo shelf: four works under their recorded licenses; Relational Mind provenance corrected"
git push
git log --oneline
