FROM python:3.12-slim
WORKDIR /app
COPY app.py /app/app.py
RUN mkdir -p /app/data
ENV PORT=8080 STATE_FILE=/app/data/state.json
EXPOSE 8080
CMD ["python3","/app/app.py"]
