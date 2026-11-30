FROM eclipse-temurin:21-jre
COPY --from=node:22-bookworm-slim /usr/local /usr/local
RUN npm i -g firebase-tools@15.37.0
WORKDIR /srv
CMD ["firebase", "emulators:start", "--project", "demo-clavis", "--only", "auth,firestore"]
