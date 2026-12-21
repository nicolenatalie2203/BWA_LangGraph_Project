# Onboarding agent app image
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first so Docker can cache this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project (data/ and output/ are mounted as volumes in compose)
COPY . .

# main.py waits for the HR decision in the console -> run it attached
# (docker compose run app) so stdin is connected
CMD ["python", "main.py"]
