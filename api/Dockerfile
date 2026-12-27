# Build and run the read-only fleet data pipeline API as a non-root user.
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY global.json global.json
COPY api/Fleet.DataPipeline.Api.sln api/Fleet.DataPipeline.Api.sln
COPY api/Fleet.DataPipeline.Api/Fleet.DataPipeline.Api.csproj api/Fleet.DataPipeline.Api/
COPY api/Fleet.DataPipeline.Api.Tests/Fleet.DataPipeline.Api.Tests.csproj api/Fleet.DataPipeline.Api.Tests/
COPY api/client/Fleet.DataPipeline.Client/Fleet.DataPipeline.Client.csproj api/client/Fleet.DataPipeline.Client/
RUN dotnet restore api/Fleet.DataPipeline.Api.sln
COPY api/ api/
RUN dotnet publish api/Fleet.DataPipeline.Api/Fleet.DataPipeline.Api.csproj \
    -c Release --no-restore -o /app/publish /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="fleet-data-pipeline-api" \
      org.opencontainers.image.revision="${GIT_SHA}"
USER $APP_UID
WORKDIR /app
ENV ASPNETCORE_URLS=http://+:8080
COPY --from=build --chown=$APP_UID:$APP_UID /app/publish .
EXPOSE 8080
ENTRYPOINT ["dotnet", "Fleet.DataPipeline.Api.dll"]
