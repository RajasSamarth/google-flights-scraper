# Apify Python + Playwright base image (bundles Chromium + matching Playwright).
# See https://hub.docker.com/r/apify/actor-python-playwright
FROM apify/actor-python-playwright:3.14-1.63.0

USER myuser

# Install Python dependencies first so Docker can cache this layer.
COPY --chown=myuser:myuser requirements.txt ./
RUN echo "Python version:" \
 && python --version \
 && echo "Pip version:" \
 && pip --version \
 && echo "Installing dependencies:" \
 && pip install -r requirements.txt \
 && echo "All installed Python packages:" \
 && pip freeze

# Copy the rest of the Actor source code.
COPY --chown=myuser:myuser . ./

# Sanity-check that the Actor code is importable.
RUN python -m compileall -q src/

# Launch the Actor.
CMD ["python", "-m", "src"]
