with src as (select * from {{ source('silver', 'iex_dam') }})

select
    delivery_date,
    period                                     as time_period,
    try_cast(purchase_bid as double)           as purchase_bid,
    try_cast(sell_bid as double)               as sell_bid,
    try_cast(mcv as double)                    as mcv,
    try_cast(final_scheduled_volume as double) as final_scheduled_volume,
    try_cast(mcp as double)                    as mcp,
    congestion,
    source_file
from src
