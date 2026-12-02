# Issue 01 - Documented startup exits without starting the server

Baseline commit: ba3494a
Environment: Windows CMD with a fresh Python virtual environment.

## Steps to reproduce
1. Extract the original source archive and open its code folder.
2. Create a fresh Python virtual environment.
3. Run the documented command: python -m app.web
4. Request http://127.0.0.1:5000/ using curl.

## Expected result
The server starts and the home page responds.

## Actual result
The command returned immediately with exit code 0 and printed no server address.
Curl returned error 7 because it could not connect to port 5000.
