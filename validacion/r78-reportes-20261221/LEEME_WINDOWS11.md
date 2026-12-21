# Actualizar Reportes en su carpeta de pruebas de MRS r78

Este paquete contiene código de **la misma aplicación**, no otra aplicación ni un instalador. No contiene audios, modelos, checkpoints ni información de clientes. No modifica ponderaciones, reglas normativas ni los componentes del especialista.

1. Cierre MRS en la carpeta de pruebas. Conserve su instalación habitual.
2. Extraiga el ZIP en una carpeta nueva, separada de su aplicación, modelos y datos.
3. Abra **ACTUALIZAR_CARPETA_PRUEBAS.cmd**. Indique su mismo `python.exe` con las bibliotecas existentes; Enter utiliza `py -3.12`.
4. Indique la raíz de su **carpeta de pruebas de código Python**, que contiene `main.py` y `app`. No seleccione un EXE, un modelo, una carpeta de audios ni una carpeta de checkpoints.
5. El verificador comprueba todos los archivos que permanecerán sin cambios. Si la base es incompatible o hay enlaces/junctions, se detiene antes de escribir. No fuerce la actualización sobre otra versión.
6. Se respalda únicamente el código que se reemplaza en una carpeta hermana `MRS_respaldo_codigo_...`. Modelos, perfiles, reglas editables y checkpoints permanecen intactos. Si falla una copia, se restaura el código respaldado.
7. Abra su mismo `INICIAR_MRS.bat` en la carpeta de pruebas, o ejecute su Python habitual con `main.py`. Ningún EXE anterior se ha actualizado.
8. Verifique el encabezado: versión funcional r78, commit del paquete, tipo de origen y DESARROLLO. La identidad de paquete se acredita comparando las fuentes instaladas; si hay mezcla o cambios, no se declara commit verificado.
9. En Reportes → Histórico importe los checkpoints originales en modo lectura. Compruebe llamadas, evaluaciones, denominador del promedio, porcentajes y exclusiones. La prueba anterior de 544 llamadas es una referencia proporcionada por la usuaria; no una constante del programa.
10. Consulte REVISAR, Graves y Cobertura. Las hipótesis automáticas no son confirmaciones humanas. Un campo ausente figura NO DISPONIBLE; no se convierte en hostilidad cero.
11. Use “Agrupar supervisores”: seleccione nombres, escriba el grupo, asigne y guarde. Por defecto Lucía/Daniela están juntas, Jovany e Isabel separadas. No hay editor JSON.
12. Seleccione formatos y exporte a una carpeta privada fuera de GitHub. Se genera Excel detallado, PowerPoint consolidado y separado por grupo, Word y PDF de una página por gestor.

No se retranscriben audios, no se ejecutan modelos para generar estos reportes y no se entrenan etiquetas automáticas. Cambios de calificación entre versiones no prueban mejor desempeño del gestor. Fechas de guardado no sustituyen fechas reales de evaluación.

Si solo dispone de una instalación compilada EXE, este actualizador no la parchea. La compilación y aceptación física de un instalador definitivo siguen pendientes. Las capturas de Cloud/Linux y los contratos de Windows Server no equivalen a aceptación física de Windows 11.
