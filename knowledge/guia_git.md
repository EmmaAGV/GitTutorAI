# Guía inicial de Git y GitHub

## Cómo guardar cambios

Git registra cambios en un repositorio. Usa `git status` para ver qué archivos
cambiaron. Con `git add archivo.py` preparas un archivo para el próximo commit.
`git diff --staged` muestra lo que preparaste. Al ejecutar
`git commit -m "Agrega una función"`, Git guarda esos cambios junto con un mensaje.

## Corregir el mensaje del último commit

Si el último commit todavía está solo en tu equipo, corre
`git commit --amend -m "Nuevo mensaje"`. Antes revisa `git diff --staged`,
porque los cambios ya preparados también pueden entrar en el commit corregido.
El comando crea un nuevo identificador para el último commit.
Si el commit ya está en una rama compartida, habla con el equipo antes de
reescribir el historial. Evita forzar la subida a una rama compartida.

## Crear una rama

Una rama permite trabajar en una tarea sin mezclar tus cambios con la rama
principal. `git switch -c practica` crea la rama y te mueve a ella.
`git branch --show-current` indica en qué rama estás. Para volver a
la rama principal, usa `git switch main` si esa es la rama principal del proyecto.

## Distinguir fetch y pull

`git fetch` descarga información del repositorio remoto y actualiza las
referencias remotas locales. La rama actual conserva sus commits y su contenido.
`git pull` descarga los cambios remotos y además intenta integrarlos en la rama
actual. Cuando quieras revisar antes de integrar, empieza con `git fetch`.

## Abrir una solicitud de cambios

En GitHub, una pull request propone incorporar cambios de una rama a otra.
Antes de abrirla, revisa el diff y escribe qué cambió y cómo lo probaste.
GitHub permite que el equipo comente y revise los cambios antes de incorporarlos.
