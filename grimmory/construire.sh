#!/bin/sh
# Construit ouverture-rapide.jar à partir du app.jar de Grimmory et du dossier src. Le Dockerfile s'en sert, il n'y a rien à lancer à la main.
set -e
mkdir -p x classes a/correctif
(cd x && jar xf ../app.jar BOOT-INF)
C="x/BOOT-INF/classes:$(ls x/BOOT-INF/lib/*.jar | tr '\n' ':')"
javac -nowarn -d classes src/rapide/*.java
for K in service/reader/CbxReaderService service/metadata/writer/CbxMetadataWriter; do
  N=$(basename $K)
  javac -nowarn -proc:none -parameters -cp "classes:$C" -d classes src/$N.java
  sha256sum x/BOOT-INF/classes/org/booklore/$K.class | cut -d' ' -f1 > a/correctif/$N.txt
  cp classes/org/booklore/$K.class a/correctif/$N.bin
  A=$(ls x/BOOT-INF/classes/org/booklore/$K*.class | wc -l); B=$(ls classes/org/booklore/$K*.class | wc -l)
  test "$A" = "$B" || { echo "$N : $B classes au lieu de $A"; exit 1; }
done
cp -r classes/rapide a/
cp src/bouton.js a/correctif/
printf 'Premain-Class: rapide.Agent\n' > m.txt
jar cfm ouverture-rapide.jar m.txt -C a .
