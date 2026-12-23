FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
ENV FINWORLD_DB=/data/warehouse.sqlite FINWORLD_STATE=/state/workspace.sqlite PYTHONDONTWRITEBYTECODE=1
# Linux host networking only; still loopback-bound, no public service.
CMD ["python","server.py"]
