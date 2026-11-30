# Alpine Container Security and Optimization Experiment

## 1. Objective

Evaluate Alpine Linux as an alternative base image to Debian
for the Authentication Service and Backend API.

The objectives were to:

- Reduce container image size.
- Reduce operating system vulnerability findings.
- Maintain application functionality.
- Preserve non-root container execution.
- Maintain database connectivity.
- Validate JWT authentication between services.
- Evaluate the suitability of Alpine for CI/CD security gates.

---

## 2. Baseline

The original application containers used:

- Base image: `python:3.12-slim`
- Operating system: Debian
- Application runtime: Python 3.12
- Application server: Gunicorn
- Container execution: Non-root user
- Database: PostgreSQL 16

### Baseline image measurements

| Metric | Debian Baseline |
|---|---:|
| Docker disk usage | Approximately 212 MB |
| Content size | Approximately 51.9 MB |
| HIGH vulnerabilities | 53 |
| CRITICAL vulnerabilities | 0 |
| Python dependency vulnerabilities | 0 |

The Trivy scan identified HIGH-severity operating system
vulnerabilities in the Debian-based images.

The CI pipeline was configured to fail when HIGH or CRITICAL
vulnerabilities were detected.

---

## 3. Alpine Experiment

The alternative image used:

```dockerfile
FROM python:3.12-alpine
