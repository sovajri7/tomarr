FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libarchive-tools && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY tomarr tomarr
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /config /bookdrop && chown 1000:1000 /config /bookdrop
USER 1000:1000
EXPOSE 7979
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD ["python","-c","import urllib.request as u;u.urlopen('http://127.0.0.1:7979/sante',timeout=4)"]
CMD ["uvicorn","tomarr.main:app","--host","0.0.0.0","--port","7979","--no-access-log"]
