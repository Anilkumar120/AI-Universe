"""Minimal worker placeholder. It intentionally does not fake AI rendering."""
import time

def main():
    print("GPU worker scaffold started. Connect a self-hosted model workflow before enabling renders.")
    while True:
        # Replace with Redis queue consumer and model-specific execution handlers.
        time.sleep(5)

if __name__ == "__main__":
    main()
