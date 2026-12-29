# Le module est écrit pour cette version de Grimmory. Il s'adapte aux suivantes, ou s'efface si elles ont trop changé.
FROM grimmory/grimmory:v3.7.0 AS modele

FROM eclipse-temurin:25-jdk AS construction
WORKDIR /t
COPY --from=modele /app/app.jar .
COPY construire.sh .
COPY src src
RUN sh construire.sh

FROM grimmory/grimmory:latest
COPY --from=construction /t/ouverture-rapide.jar /app/ouverture-rapide.jar
ENV JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS} -javaagent:/app/ouverture-rapide.jar"
