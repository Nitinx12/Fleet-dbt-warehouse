# Fleet.DataPipeline.Client

Read-only .NET client (net8.0; net10.0) for the Fleet data pipeline API (`0.2.0`).

```csharp
using Fleet.DataPipeline.Client;

using var http = new HttpClient { BaseAddress = new Uri("http://localhost:8080") };
var client = new FleetDataPipelineClient(http, apiKey: "<FLEET_API_KEY>");

var health = await client.GetHealthAsync();
var costs = await client.GetTruckCostMonthlyAsync(new TruckCostQuery(MonthKey: 202501, Page: 1, PageSize: 50));
var summary = await client.GetTruckCostMonthlySummaryAsync(new TruckCostSummaryQuery(MonthKey: 202501));
var csv = await client.GetTruckCostMonthlyCsvAsync(new TruckCostQuery(MonthKey: 202501));
var runs = await client.GetPipelineRunsAsync(new PipelineRunQuery(Status: "SUCCEEDED", Page: 1, PageSize: 20));
var run = await client.GetPipelineRunByIdAsync(42);
var freshness = await client.GetPipelineFreshnessAsync();
```

All monetary values are `decimal`, responses are paginated, and no endpoint writes to the warehouse.
