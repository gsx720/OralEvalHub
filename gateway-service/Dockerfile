FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /app
COPY pom.xml .
COPY src ./src
RUN mkdir -p /root/.m2 && printf '%s\n' \
  '<settings xmlns="http://maven.apache.org/SETTINGS/1.0.0">' \
  '  <mirrors><mirror>' \
  '    <id>aliyun</id><mirrorOf>*</mirrorOf>' \
  '    <url>https://maven.aliyun.com/repository/public</url>' \
  '  </mirror></mirrors>' \
  '</settings>' > /root/.m2/settings.xml \
  && mvn -q -DskipTests package

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=build /app/target/gateway-service-1.0.0.jar app.jar
EXPOSE 8088
ENTRYPOINT ["java","-jar","/app/app.jar"]
