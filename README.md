# PowerGrid AI – PMU Cyberattack Detection and Analysis

## Project Overview
This project focuses on analyzing Phasor Measurement Unit (PMU)
data and simulating cyberattacks in power systems using Python.

## Technologies Used
- Python
- Pandas
- Excel

## Project Objectives
- Analyze normal PMU operating data.
- Study False Data Injection (FDI) attacks.
- Study Time Synchronization Attacks (TSA).
- Generate simulated PMU measurements.
- Create labeled datasets for cybersecurity analysis.

## Attack Simulation
Two attack scenarios are currently simulated:

1. FDI Attack:
   Manipulates electrical measurements such as voltage and current.
   Active and reactive power are recalculated.

2. TSA Attack:
   Introduces timestamp offsets while keeping electrical
   measurements unchanged.

## Current Progress
- PMU data generation completed.
- Synthetic normal dataset generated.
- FDI and TSA scenarios simulated.
- Combined labeled dataset generated.

## Future Work
- Feature extraction and preprocessing.
- Machine learning-based attack detection.
- Physics-informed analysis.
- Python backend and HTML dashboard.
- Continuous simulated PMU monitoring.
