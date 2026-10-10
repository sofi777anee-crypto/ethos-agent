# Long-running APK worker service. Dashboard and worker are separate processes.
FROM gradle:8.11.1-jdk17

ARG ANDROID_CMDLINE_TOOLS=11076708
ARG ANDROID_API_LEVEL=35
ARG ANDROID_BUILD_TOOLS=35.0.0
ARG ANDROID_COMPAT_BUILD_TOOLS=34.0.0

ENV ANDROID_SDK_ROOT=/opt/android-sdk \
    ANDROID_HOME=/opt/android-sdk \
    GRADLE_USER_HOME=/opt/gradle-cache \
    APK_WORKSPACE_ROOT=/workspace-root \
    APK_WORKER_DB=/var/lib/hermes-apk-worker/jobs.sqlite3 \
    APK_ARTIFACT_ROOT=/var/lib/hermes-apk-worker/artifacts \
    PATH=/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/emulator:$PATH

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip git python3 python3-pip \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p "${ANDROID_SDK_ROOT}/cmdline-tools" /opt/gradle-cache /workspace-root /var/lib/hermes-apk-worker/artifacts \
    && curl -fsSL "https://dl.google.com/android/repository/commandlinetools-linux-${ANDROID_CMDLINE_TOOLS}_latest.zip" -o /tmp/cmdline-tools.zip \
    && unzip -q /tmp/cmdline-tools.zip -d "${ANDROID_SDK_ROOT}/cmdline-tools" \
    && mv "${ANDROID_SDK_ROOT}/cmdline-tools/cmdline-tools" "${ANDROID_SDK_ROOT}/cmdline-tools/latest" \
    && yes | sdkmanager --licenses >/dev/null \
    && sdkmanager "platform-tools" "platforms;android-${ANDROID_API_LEVEL}" "build-tools;${ANDROID_BUILD_TOOLS}" "build-tools;${ANDROID_COMPAT_BUILD_TOOLS}" \
    && python3 -m pip install --no-cache-dir "fastapi==0.141.1" "uvicorn[standard]==0.41.0" \
    && rm -f /tmp/cmdline-tools.zip \
    && chown -R gradle:gradle /opt/android-sdk /opt/gradle-cache /workspace-root /var/lib/hermes-apk-worker

COPY --chown=gradle:gradle apk_worker /opt/hermes/apk_worker
COPY --chmod=0755 docker/apk-worker-entrypoint.sh /usr/local/bin/apk-worker-entrypoint
WORKDIR /opt/hermes
USER gradle

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"
ENTRYPOINT ["/usr/local/bin/apk-worker-entrypoint"]
CMD ["python3", "-m", "uvicorn", "apk_worker.service:app", "--host", "0.0.0.0", "--port", "8080"]
