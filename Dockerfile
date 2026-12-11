FROM swift:6.4.3-noble@sha256:2bc2056cd84d930f86b8a292858f7696b0e469e95d06cd74f4a542666dd32222 AS build
WORKDIR /package
COPY Package* ./
COPY Sources Sources
COPY Tests Tests
RUN set -eu; \
    if [ -f Package.resolved ]; then set -- --disable-automatic-resolution; else set --; fi; \
    swift build -c release -j 2 --product swift-pipeline-example "$@"; \
    cp "$(swift build -c release --show-bin-path)/swift-pipeline-example" /swift-pipeline-example

FROM swift:6.4.3-noble-slim@sha256:89834dbf6746338e3f5fcc243fcb3a05ab0f81d965cfa5aee28e5c95392433fe
COPY --from=build /swift-pipeline-example /usr/local/bin/
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/swift-pipeline-example"]
