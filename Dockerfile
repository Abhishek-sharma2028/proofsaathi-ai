FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2 OMP_THREAD_LIMIT=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/* && useradd -m relay
WORKDIR /srv
COPY runtime.txt .
RUN pip install --no-cache-dir -r runtime.txt
COPY app.py engine.py forms.py model.json ./
COPY tessdata ./tessdata
COPY web ./web
RUN mkdir /srv/data && chown relay /srv/data
USER relay
CMD ["sh","-c","exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8787} --no-access-log"]
