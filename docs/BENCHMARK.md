# PostgreSQL benchmark

Local run with **100,000** synthetic log records on Windows 11 using Python 3.12 and PostgreSQL 16.16. The deterministic generator used seed 42 and timestamps relative to the run. Creating and committing the dataset took **60.63 seconds**.

| Endpoint workload | p50 | p95 |
| --- | ---: | ---: |
| Newest 25 logs | 6.97 ms | 8.18 ms |
| Full-text search with service and severity filters | 12.39 ms | 14.24 ms |
| Page 2,000 using offset pagination | 141.91 ms | 217.15 ms |
| Seven-day analytics with previous-period totals | 262.06 ms | 313.20 ms |
| First page of grouped errors | 70.47 ms | 77.69 ms |

Reproduce from `backend/` with locked development dependencies and a migrated disposable PostgreSQL database.

```sh
python -m loglens.benchmark --count 100000 --runs 20
```

The script runs one warm-up followed by 20 sequential calls per endpoint. It measures authenticated requests through FastAPI's in-process TestClient, including database work and response serialization. The script creates a separate benchmark account and project and cleans them up. The measurements exclude browser, proxy, and network time and represent a single-client run. The sample does not establish concurrent throughput or container performance.
