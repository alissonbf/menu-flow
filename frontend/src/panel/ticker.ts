// Em um worker, o intervalo se mantém mesmo com a aba em segundo plano.
setInterval(() => postMessage(null), 5000)
