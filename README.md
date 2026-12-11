# StreamFlix – API con Alta Disponibilidad y Tolerancia a Fallos

```
Navegador → Nginx :8080 (sirve el frontend en / y balancea la API en /api)
            ─┬→ api1 ┐
                       ├→ api2 ├→ db-primary (escrituras) ⇄ db-replica (lecturas, streaming)
                       └→ api3 ┘
```

## Levantar
```
docker compose up -d --build
docker compose ps
```
- **Frontend:** http://localhost:8080
- API (Swagger): http://localhost:8080/api/docs
- Estado del clúster: http://localhost:8080/api/health
- Primario en `localhost:5433`, réplica en `localhost:5434` (usuario `postgres`, clave `postgres123`)

## Demo (abre 2 terminales)
**Terminal 1** – tráfico continuo: `powershell -ExecutionPolicy Bypass -File probar.ps1`

**Terminal 2** – fallos:
1. **Cae una API**: `docker compose stop api1` → el tráfico sigue por api2/api3 sin errores.
   Recuperar: `docker compose start api1`
2. **Cae el primario**: `docker compose stop db-primary`
   - Las lecturas siguen (la réplica responde).
   - Las escrituras devuelven 503 hasta promover la réplica.
3. **Failover**: `docker compose exec db-replica psql -U postgres -c "SELECT pg_promote();"`
   - La API detecta sola el nuevo primario; los POST vuelven a funcionar.
4. Estado del clúster: http://localhost:8080/api/health (el frontend lo muestra arriba en vivo)

Prueba de escritura:
```
curl -X POST http://localhost:8080/api/favoritos -H "Content-Type: application/json" -d "{\"perfil_id\":1,\"serie_id\":3}"
```

## Reiniciar desde cero
`docker compose down -v`

## Limitaciones (menciónalas en la exposición)
- El failover es manual (`pg_promote`). Para failover automático en producción se usa Patroni o repmgr.
- Replicación asíncrona: un fallo puede perder las últimas transacciones aún no replicadas.
- Tras promover la réplica, el primario antiguo no se reintegra solo; usa `down -v` para reiniciar.
