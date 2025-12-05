import pandas as pd
import sys

# Define column names according to the CSV structure
column_names = [
    'Aggregate tradeId', 
    'Price', 
    'Quantity', 
    'First tradeId', 
    'Last tradeId', 
    'Timestamp', 
    'Was the buyer the maker', 
    'Was the trade the best price match'
]

# Read the CSV file without a header
file_path = sys.argv[1]  # Replace with your CSV file path
df = pd.read_csv(file_path, delimiter=',', header=None, names=column_names, dtype= {
        'Aggregate tradeId': int, 
        'Price': float, 
        'Quantity': float, 
        'First tradeId': int, 
        'Last tradeId': int, 
        'Timestamp': int, 
        'Was the buyer the maker': bool, 
        'Was the trade the best price match': bool
    }
)

print(df.dtypes)

# Check for issues in 'Quantity' column
invalid_quantity_count = df['Quantity'].apply(lambda x: not isinstance(x, (int, float))).sum()
if invalid_quantity_count > 0:
    print(f"Issues found: {invalid_quantity_count} invalid entries in 'Quantity' column.")

# Convert 'Quantity' to numeric, forcing coercion of invalid values to NaN
df['Quantity'] = pd.to_numeric(df['Quantity'], errors='coerce')

# Check for NaNs in Quantity after conversion
if df['Quantity'].isna().any():
    print(f"Issues found: {df['Quantity'].isna().sum()} entries in 'Quantity' column are NaN after conversion.")

# Check for issues in 'Was the buyer the maker' column
if df['Was the buyer the maker'].dtype != 'bool':
    print("Warning: 'Was the buyer the maker' column may not be in boolean format. Please check.")

# Convert 'Was the buyer the maker' to boolean
df['Was the buyer the maker'] = df['Was the buyer the maker'].astype(bool)

# Adjust the Quantity based on 'Was the buyer the maker'
df['Quantity'] = df.apply(lambda x: -x['Quantity'] if x['Was the buyer the maker'] else x['Quantity'], axis=1)

# Compute mean and variance of the trade quantity
mean_quantity = df['Quantity'].mean()
variance_quantity = df['Quantity'].var()

# Output results
if pd.notna(mean_quantity) and pd.notna(variance_quantity):
    print(f'Mean Quantity: {mean_quantity}')
    print(f'Variance of Quantity: {variance_quantity}')
else:
    print("Mean and variance could not be computed; check for invalid data.")

# Calculate average trades per second
# Convert Timestamp to seconds
df['Timestamp'] = df['Timestamp'] / 1_000_000  # Convert from microseconds to seconds

# Get the start and end timestamps
min_timestamp = df['Timestamp'].min()
max_timestamp = df['Timestamp'].max()

# Calculate the total number of trades and duration in seconds
total_trades = len(df)
duration_seconds = max_timestamp - min_timestamp

# Calculate average trades per second, handling cases where duration is zero
if duration_seconds > 0:
    average_trades_per_second = total_trades / duration_seconds
    print(f'Average Trades per Second: {average_trades_per_second:.2f}')
else:
    print("Unable to calculate average trades per second: Duration is zero.")
