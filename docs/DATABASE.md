# Database schema

The database stores only saved places and recorded readings. Live data is never stored unless the collector runs.

## SQLite (default, `instance/clearair.db`)

```sql
places(id TEXT PK, name TEXT, latitude REAL, longitude REAL, created_at TEXT)
snapshots(place_id -> places.id ON DELETE CASCADE, observed_at TEXT,
          source TEXT CHECK IN ('model','station'),
          pm2_5 REAL, pm10 REAL, us_aqi INT, eu_aqi INT, in_aqi INT,
          station_name TEXT, distance_km REAL,
          PRIMARY KEY (place_id, source, observed_at))
```

`id` is a hash of the coordinates rounded to 3 decimals, so saving the same spot twice updates it.
Rows older than `SNAPSHOT_RETENTION_DAYS` are deleted on each write. `source='station'` rows never contain an AQI.
Queries are parameterised; column names come from constants.

## DynamoDB (single table, `STORAGE_BACKEND=dynamodb`)

| pk | sk | attributes |
|---|---|---|
| `PLACE` | place id | name, latitude, longitude, created_at |
| `SNAP#<place id>` | `<observed_at>#<source>` | readings as above, `ttl` (epoch seconds; TTL enabled on the table) |

Pay-per-request billing. Created by `aws/template.yaml`; for local development the app creates it on the emulator.
