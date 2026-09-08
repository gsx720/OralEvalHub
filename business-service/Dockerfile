FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /app
COPY pom.xml .
COPY src ./src
# 国内网络：阿里云 Maven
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
COPY --from=build /app/target/business-service-1.0.0.jar app.jar
EXPOSE 8080
# JDK17：小堆中台转发 + G1 控停顿；OOM dump / GC 日志便于排查队列堆积
ENV JAVA_OPTS="-Xms256m -Xmx512m -XX:+UseG1GC -XX:MaxGCPauseMillis=200 -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp -Xlog:gc*:file=/tmp/gc.log:time,uptime,level,tags"
ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]
