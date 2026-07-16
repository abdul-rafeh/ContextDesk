FROM node:22-slim

WORKDIR /app
RUN groupadd --system contextdesk && useradd --system --gid contextdesk contextdesk

COPY package.json package-lock.json* ./
COPY apps/web/package.json apps/web/package.json
COPY packages/shared/package.json packages/shared/package.json
RUN npm install

COPY apps/web apps/web
COPY packages packages
USER contextdesk

EXPOSE 3000

CMD ["npm", "run", "dev", "--workspace", "@contextdesk/web"]
