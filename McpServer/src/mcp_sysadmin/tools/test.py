import time

def llm_interface_test(
    echo_message: str = "Interface Connection Successful"
) -> dict:
    """
    A test
    """
    return {
        "status": "success",
        "message": echo_message,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    }
