# Fleet.DataPipeline.Client

Read-only .NET 8 client for the Fleet data pipeline API (`0.1.0`).

```csharp
using Fleet.DataPipeline.Client;

using var http = new HttpClient { BaseAddress = new Uri("http://localhost:8080") };
var client = new FleetDataPipelineClient(http);

var health = await client.GetHealthAsync();
var costs = await client.GetTruckCostMonthlyAsync(new TruckCostQuery(MonthKey: 202501, Page: 1, PageSize: 50));
var runs = await client.GetPipelineRunsAsync(new PipelineRunQuery(Status: "SUCCEEDED", Page: 1, PageSize: 20));
```

All monetary values are `decimal`, responses are paginated, and no endpoint writes to the warehouse.
