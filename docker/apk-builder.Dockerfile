# Standalone Android build worker image for Hermes web APK projects.
# It is intentionally separate from the dashboard image and contains no app credentials.
FROM gradle:8.11.1-jdk17

ARG ANDROID_CMDLINE_TOOLS=11076708
ARG ANDROID_API_LEVEL=35
ARG ANDROID_BUILD_TOOLS=35.0.0

ENV ANDROID_SDK_ROOT=/opt/android-sdk \
    ANDROID_HOME=/opt/android-sdk \
    GRADLE_USER_HOME=/opt/gradle-cache \
    PATH=/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/emulator:$PATH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip git \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p "${ANDROID_SDK_ROOT}/cmdline-tools" /opt/gradle-cache \
    && curl -fsSL "https://dl.google.com/android/repository/commandlinetools-linux-${ANDROID_CMDLINE_TOOLS}_latest.zip" -o /tmp/cmdline-tools.zip \
    && unzip -q /tmp/cmdline-tools.zip -d "${ANDROID_SDK_ROOT}/cmdline-tools" \
    && mv "${ANDROID_SDK_ROOT}/cmdline-tools/cmdline-tools" "${ANDROID_SDK_ROOT}/cmdline-tools/latest" \
    && yes | sdkmanager --licenses >/dev/null \
    && sdkmanager "platform-tools" "platforms;android-${ANDROID_API_LEVEL}" "build-tools;${ANDROID_BUILD_TOOLS}" \
    && rm -f /tmp/cmdline-tools.zip \
    && chmod -R a+rX "${ANDROID_SDK_ROOT}" /opt/gradle-cache

WORKDIR /workspace
USER gradle

# Readiness probe used by container schedulers and deployment checks.
HEALTHCHECK --interval=30s --timeout=10s --retries=3 CMD java -version >/dev/null 2>&1 && gradle --version >/dev/null 2>&1 && test -x "${ANDROID_SDK_ROOT}/platform-tools/adb" && test -x "${ANDROID_SDK_ROOT}/build-tools/${ANDROID_BUILD_TOOLS}/apksigner" && test -x "${ANDROID_SDK_ROOT}/build-tools/${ANDROID_BUILD_TOOLS}/zipalign"

ENTRYPOINT ["gradle"]
CMD ["--version"]
