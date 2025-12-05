import struct

record_struct = struct.Struct("<Q200f")  # uint64 timestamp + 200 floats
record_size = record_struct.size

in_path = "data/xrpusdt.bin"

records = []

with open(in_path, "rb") as f:
    while chunk := f.read(record_size):
        if len(chunk) != record_size:
            break
        ts, *floats = record_struct.unpack(chunk)
        records.append((ts, floats))

print("Loaded records:", len(records))
print("First timestamp:", records[0][0])
print("First 10 floats:", records[0][1][:10])
