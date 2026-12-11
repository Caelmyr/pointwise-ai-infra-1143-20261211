FROM python:3.11-slim
WORKDIR /opt/scribe
COPY src/ src/
ENV PYTHONPATH=/opt/scribe/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 23342
CMD ["python", "-B", "-m", "scribegauge", "--room", "/var/lib/scribe", "serve", "--listen", "0.0.0.0"]
