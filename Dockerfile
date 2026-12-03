FROM python:3.12-slim

# iputils-ping: commande ping utilisee par le scan reel sous Linux
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app app
COPY static static

# mode demo par defaut: dans un conteneur, la detection automatique ne voit pas le reseau de la maison
ENV LANMON_DEMO=1

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
