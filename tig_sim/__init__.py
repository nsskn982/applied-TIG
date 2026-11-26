"""Sensor simulation for the TIG demo.

Modules are independent building blocks:
    catalogue  - which sensors exist (read from config/sensors.csv)
    models     - how a healthy sensor behaves, one model per sensor type
    faults     - how a broken sensor misbehaves (dead / stuck / spike)
    formats    - line protocol and CSV encoders for sample data
    publisher  - MQTT transport (the only module that needs paho-mqtt)
"""
