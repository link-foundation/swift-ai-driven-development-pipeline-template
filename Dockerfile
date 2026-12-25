FROM swift:6.4.4-noble@sha256:bebbd782deedca01bba833c13bc9c59fdedfe021d6ef297d257e2ea316998a64 AS build
WORKDIR /package
COPY Package* ./
COPY Sources Sources
COPY Tests Tests
RUN set -eu; \
    if [ -f Package.resolved ]; then set -- --disable-automatic-resolution; else set --; fi; \
    swift build -c release -j 2 --product swift-pipeline-example "$@"; \
    cp "$(swift build -c release --show-bin-path)/swift-pipeline-example" /swift-pipeline-example

FROM swift:6.4.4-noble-slim@sha256:4ac83d10b2403cabf73a006681de0b173b9cb6f9102239649bf7c8203615518f
COPY --from=build /swift-pipeline-example /usr/local/bin/
USER 65532:65532
ENTRYPOINT ["/usr/local/bin/swift-pipeline-example"]
