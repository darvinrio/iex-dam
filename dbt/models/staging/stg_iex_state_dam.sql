with src as (select * from {{ source('silver', 'iex_state_dam') }})

select
    try_strptime(delivery_date, '%d/%m/%Y')::date as delivery_date,
    time_period,
    try_cast(cleared_buy_mw as double)  as cleared_buy_mw,
    try_cast(cleared_sell_mw as double) as cleared_sell_mw,
    try_cast(price_rs_mwh as double)    as price_rs_mwh,
    bid_area,
    state,
    month,
    source_file
from src
