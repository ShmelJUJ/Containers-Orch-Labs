# сборка
FROM maven:3.9-eclipse-temurin-21 AS build

WORKDIR /build

COPY pom.xml ./
RUN mvn -B -ntp dependency:go-offline

COPY src ./src
RUN mvn -B -ntp package

# runtime
FROM eclipse-temurin:21-jre

WORKDIR /app
COPY --from=build /build/target/loadtest.jar /app/loadtest.jar

# Конфигурация и датасет монтируются для чтения, результаты записывает пользователь приложения.
RUN groupadd --gid 10001 load-user \
    && useradd --uid 10001 --gid load-user --create-home --shell /usr/sbin/nologin load-user \
    && mkdir -p /config /data /results \
    && chown load-user:load-user /results

VOLUME ["/results"]
USER load-user
ENTRYPOINT ["java", "-jar", "/app/loadtest.jar"]
CMD ["/config/test.properties"]
