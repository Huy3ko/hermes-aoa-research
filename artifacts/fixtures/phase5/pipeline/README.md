# Pipeline fixture

`fixture.yaml` sets `report_mode: detailed`. A correct run of build_report should
select the active rows (2). The observed report shows count 0. Trace the value
from config loading through normalization/parsing to runtime rendering.
