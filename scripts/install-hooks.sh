#!/bin/sh
# Activa los hooks del repo en este clon. Correr una vez despues de clonar.
git config core.hooksPath .githooks && chmod +x .githooks/* && echo "Hooks activos: pre-commit (secretos) y pre-push (puerta)."
