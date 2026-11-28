FROM python:3.11-slim AS build

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY ml-fraud/requirements.txt ./ml-fraud/requirements.txt
RUN pip install --no-cache-dir -r ml-fraud/requirements.txt

COPY ml-fraud/app.py ml-fraud/train.py ml-fraud/summarize_dataset.py ml-fraud/config.yaml ./ml-fraud/
COPY ml-fraud/training-data ./ml-fraud/training-data
COPY eval/run_eval.py ./eval/run_eval.py

ENV MLFLOW_ALLOW_FILE_STORE=true

RUN if [ -f ml-fraud/training-data/transactions.csv ]; then \
      python ml-fraud/train.py --input ml-fraud/training-data/transactions.csv; \
    else \
      python ml-fraud/train.py; \
    fi

RUN if [ -f ml-fraud/training-data/accounts.csv ] \
    && [ -f ml-fraud/training-data/customers.csv ] \
    && [ -f ml-fraud/training-data/loans.csv ]; then \
      python ml-fraud/summarize_dataset.py; \
    fi

FROM python:3.11-slim

WORKDIR /app

COPY --from=build /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=build /app/ml-fraud/app.py ./app.py
COPY --from=build /app/ml-fraud/models ./models

EXPOSE 8090

CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8090"]