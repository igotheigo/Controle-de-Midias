FROM python:3.13-alpine
WORKDIR /app
COPY app.py index.html /app/
ENV PYTHONUNBUFFERED=1 PORT=8000 DATA=/data
EXPOSE 8000
CMD ["python", "-I", "/app/app.py"]
