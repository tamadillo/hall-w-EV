FROM python:3.13-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends espeak-ng && \
    rm -rf /var/lib/apt/lists/*

COPY server.py /server.py

EXPOSE 8500
CMD ["python3", "/server.py"]
