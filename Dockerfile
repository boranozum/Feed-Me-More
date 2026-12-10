# Lambda container image. Aynı image lokalde ve home lab'de CLI olarak da çalışır:
#   docker run --entrypoint feedmemore <image> run-daily --dry-run
FROM public.ecr.aws/lambda/python:3.13

COPY pyproject.toml ${LAMBDA_TASK_ROOT}/
COPY src ${LAMBDA_TASK_ROOT}/src
RUN pip install --no-cache-dir ${LAMBDA_TASK_ROOT}

COPY config ${LAMBDA_TASK_ROOT}/config
ENV FMM_CONFIG_DIR=${LAMBDA_TASK_ROOT}/config

CMD ["feedmemore.handler.handler"]
