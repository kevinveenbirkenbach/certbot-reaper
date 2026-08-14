FROM python:3.14-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends openssl \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir certbot

WORKDIR /src
COPY . /src

RUN pip install --no-cache-dir .

CMD ["sh", "/src/tests/e2e/run.sh"]
