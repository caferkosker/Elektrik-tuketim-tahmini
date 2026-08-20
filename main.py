from dotenv import load_dotenv
from eptr2 import EPTR2
from eptr2.composite import get_hourly_consumption_and_forecast_data
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

load_dotenv()

eptr = EPTR2(use_dotenv=True, recycle_tgt=True)

df = get_hourly_consumption_and_forecast_data(
    start_date="2025-01-15",
    end_date="2025-01-15",
    eptr=eptr
)

print(df.nunique())
print(df.info())
print(df.columns.tolist())


