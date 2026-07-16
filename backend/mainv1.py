from fastapi import FastAPI
import psycopg

from secrets_local import (
    POSTGRES_HOST,
    POSTGRES_PORT,
    POSTGRES_DB,
    POSTGRES_USER,
    POSTGRES_PASSWORD,
)

app = FastAPI(title="CRD Dashboard API")


def get_connection():
    return psycopg.connect(
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
        dbname=POSTGRES_DB,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
    )


@app.get("/api/health")
def health():
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()

        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception as error:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(error),
        }

from datetime import date
from fastapi import Query


@app.get("/api/metrics")
def get_metrics(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
):
    conditions = [
        "is_reportable = TRUE",
        "is_subtask = FALSE",
    ]
    params = []

    if from_date:
        conditions.append(
            "created_at >= (%s::date AT TIME ZONE 'Asia/Kolkata')"
        )
        params.append(from_date)

    if to_date:
        conditions.append(
            "created_at < (%s::date AT TIME ZONE 'Asia/Kolkata')"
        )
        params.append(to_date)

    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT
            environment,
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE rca_present) AS rca_present,
            COUNT(*) FILTER (WHERE ca_present) AS ca_present,
            COUNT(*) FILTER (WHERE pa_present) AS pa_present,
            COUNT(*) FILTER (
                WHERE rca_present
                  AND ca_present
                  AND pa_present
            ) AS all_three_present
        FROM issues
        WHERE {where_clause}
        GROUP BY environment
        ORDER BY environment;
    """

    result = {
        "production": {
            "count": 0,
            "rca": {"present": 0, "missing": 0},
            "ca": {"present": 0, "missing": 0},
            "pa": {"present": 0, "missing": 0},
            "all_three_present": 0,
        },
        "uat": {
            "count": 0,
            "rca": {"present": 0, "missing": 0},
            "ca": {"present": 0, "missing": 0},
            "pa": {"present": 0, "missing": 0},
            "all_three_present": 0,
        },
    }

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)

            for row in cursor.fetchall():
                environment = row[0]
                total = row[1]

                if environment not in result:
                    continue

                result[environment] = {
                    "count": total,
                    "rca": {
                        "present": row[2],
                        "missing": total - row[2],
                    },
                    "ca": {
                        "present": row[3],
                        "missing": total - row[3],
                    },
                    "pa": {
                        "present": row[4],
                        "missing": total - row[4],
                    },
                    "all_three_present": row[5],
                }

    return {
        "period": {
            "from": from_date,
            "to": to_date,
            "timezone": "Asia/Kolkata",
            "basis": "created_at",
        },
        "metrics": result,
    }

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[  
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)