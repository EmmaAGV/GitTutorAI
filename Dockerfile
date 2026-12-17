FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m tutor && mkdir data && chown tutor data
COPY tutor.py web_app.py ./
COPY templates templates
COPY static static
COPY knowledge knowledge
USER tutor
CMD ["sh","-c","python tutor.py index && exec waitress-serve --listen=0.0.0.0:8080 web_app:app"]
