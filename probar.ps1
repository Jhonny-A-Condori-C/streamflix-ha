# Lanza peticiones continuas y muestra qué instancia y qué nodo de BD respondió
while ($true) {
  try {
    $r = Invoke-WebRequest -Uri http://localhost:8080/api/peliculas -UseBasicParsing -TimeoutSec 5
    "{0}  {1}  API={2}  BD={3}" -f (Get-Date -Format HH:mm:ss), $r.StatusCode, $r.Headers['X-Instance'], $r.Headers['X-DB-Node']
  } catch {
    "{0}  ERROR {1}" -f (Get-Date -Format HH:mm:ss), $_.Exception.Message
  }
  Start-Sleep -Milliseconds 700
}
