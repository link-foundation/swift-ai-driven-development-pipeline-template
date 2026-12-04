FROM swift:6.4.2-noble@sha256:97b9d09f1e922ee794067ea8eec4874083c97d2d5027a6a409e398d82ebca016 AS build
WORKDIR /package
COPY Package* ./
COPY Sources Sources
COPY Tests Tests
RUN set -eu; \
    if [ -f Package.resolved ]; then set -- --disable-automatic-resolution; else set --; fi; \
    swift build -c release -j 2 --product swift-pipeline-example "$@"; \
    cp "$(swift build -c release --show-bin-path)/swift-pipeline-example" /swift-pipeline-example

FROM swift:6.4.2-noble-slim@sha256:3bb412f41b0edc30b49e8cf41ae4f41c308e88212fef4ec4cc9a172db9ce9883
COPY --from=build /swift-pipeline-example /usr/local/bin/
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/swift-pipeline-example"]
