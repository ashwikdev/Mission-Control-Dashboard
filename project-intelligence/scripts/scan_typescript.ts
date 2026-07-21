#!/usr/bin/env node
/* Extract TypeScript/TSX symbols, imports, React relationships, routes, and API calls. */

import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const ts = require(path.resolve(scriptDirectory, "../../frontend/node_modules/typescript"));

const root = path.resolve(process.argv[2] || ".");
const sourceRoot = path.join(root, "frontend", "src");
const nodes = [];
const edges = [];
const symbols = [];
const frontendRoutes = [];
const apiRequests = [];
const errors = [];

function relative(file) {
  return path.relative(root, file).split(path.sep).join("/");
}

function walk(directory) {
  const files = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (entry.name === "node_modules" || entry.name === "dist" || entry.name.includes(".before_")) continue;
    const target = path.join(directory, entry.name);
    if (entry.isDirectory()) files.push(...walk(target));
    else if (/\.(ts|tsx)$/.test(entry.name) && !entry.name.endsWith(".d.ts")) files.push(target);
  }
  return files;
}

function addNode(record) {
  nodes.push(record);
  return record.id;
}

function addSymbol(file, name, type, sourceNode) {
  const rel = relative(file);
  const record = {
    id: `typescript:${rel}:${name}`,
    type,
    name,
    qualified_name: name,
    file: rel,
    line: sourceNode.getSourceFile().getLineAndCharacterOfPosition(sourceNode.getStart()).line + 1,
  };
  addNode(record);
  symbols.push(record);
  edges.push({ from: `file:${rel}`, to: record.id, type: "DECLARES" });
  return record.id;
}

function resolveImport(file, specifier) {
  if (!specifier.startsWith(".")) return null;
  const base = path.resolve(path.dirname(file), specifier);
  for (const candidate of [base + ".ts", base + ".tsx", path.join(base, "index.ts"), path.join(base, "index.tsx")]) {
    if (fs.existsSync(candidate)) return relative(candidate);
  }
  return null;
}

function expressionText(node, sourceFile) {
  if (!node) return null;
  if (ts.isStringLiteralLike(node)) return node.text;
  if (ts.isNoSubstitutionTemplateLiteral(node)) return node.text;
  if (ts.isTemplateExpression(node)) {
    let value = node.head.text;
    for (const span of node.templateSpans) {
      value += `{${span.expression.getText(sourceFile)}}${span.literal.text}`;
    }
    return value;
  }
  return null;
}

function jsxAttribute(opening, name) {
  const attribute = opening.attributes.properties.find(
    (item) => ts.isJsxAttribute(item) && item.name.getText() === name,
  );
  if (!attribute || !attribute.initializer) return null;
  if (ts.isStringLiteral(attribute.initializer)) return attribute.initializer.text;
  if (ts.isJsxExpression(attribute.initializer) && attribute.initializer.expression) {
    return attribute.initializer.expression.getText();
  }
  return null;
}

for (const file of walk(sourceRoot).sort()) {
  const rel = relative(file);
  const fileId = `file:${rel}`;
  const sourceText = fs.readFileSync(file, "utf8");
  const sourceFile = ts.createSourceFile(
    file,
    sourceText,
    ts.ScriptTarget.Latest,
    true,
    file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  addNode({ id: fileId, type: "file", language: file.endsWith(".tsx") ? "tsx" : "typescript", file: rel });
  const currentSymbols = [];

  function visit(node) {
    let pushed = false;
    if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
      const specifier = node.moduleSpecifier.text;
      const target = resolveImport(file, specifier);
      const targetId = target ? `file:${target}` : `external:${specifier}`;
      if (!target) addNode({ id: targetId, type: "external_module", name: specifier });
      edges.push({ from: fileId, to: targetId, type: "IMPORTS" });
    } else if (ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node)) {
      addSymbol(file, node.name.text, ts.isInterfaceDeclaration(node) ? "typescript_interface" : "typescript_type", node);
    } else if (ts.isFunctionDeclaration(node) && node.name) {
      const name = node.name.text;
      const type = /^[A-Z]/.test(name) && file.endsWith(".tsx") ? "react_component" : name.startsWith("use") ? "hook" : "function";
      currentSymbols.push(addSymbol(file, name, type, node));
      pushed = true;
    } else if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer &&
               (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer))) {
      const name = node.name.text;
      const type = /^[A-Z]/.test(name) && file.endsWith(".tsx") ? "react_component" : name.startsWith("use") ? "hook" : "function";
      currentSymbols.push(addSymbol(file, name, type, node));
      pushed = true;
    } else if (ts.isClassDeclaration(node) && node.name) {
      const name = node.name.text;
      const type = /^[A-Z]/.test(name) && file.endsWith(".tsx") ? "react_component" : "class";
      currentSymbols.push(addSymbol(file, name, type, node));
      pushed = true;
    }

    if (ts.isCallExpression(node)) {
      const caller = currentSymbols[currentSymbols.length - 1] || fileId;
      const called = node.expression.getText(sourceFile);
      if (/^use[A-Z]/.test(called)) {
        edges.push({ from: caller, to: `hook:${called}`, type: "USES_HOOK", name: called });
      }
      if (called === "apiRequest") {
        const requestPath = expressionText(node.arguments[0], sourceFile);
        let method = "GET";
        const options = node.arguments[1];
        if (options && ts.isObjectLiteralExpression(options)) {
          const methodProperty = options.properties.find(
            (item) => ts.isPropertyAssignment(item) && item.name.getText(sourceFile) === "method",
          );
          if (methodProperty) method = expressionText(methodProperty.initializer, sourceFile) || method;
        }
        if (requestPath) {
          const cleanPath = requestPath.split("${query}")[0].replace(/\{query\}$/, "");
          const requestId = `client_api:${method}:${cleanPath}`;
          addNode({ id: requestId, type: "api_request", method, path: cleanPath, file: rel });
          edges.push({ from: caller, to: requestId, type: "REQUESTS_API" });
          apiRequests.push({ method, path: cleanPath, file: rel, caller });
        }
      }
    }

    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      const tagName = node.tagName.getText(sourceFile);
      const caller = currentSymbols[currentSymbols.length - 1] || fileId;
      if (/^[A-Z]/.test(tagName) && tagName !== "Route" && tagName !== "Routes") {
        edges.push({ from: caller, to: `react_component:${tagName}`, type: "RENDERS", name: tagName });
      }
      if (tagName === "Route") {
        const routePath = jsxAttribute(node, "path");
        const indexRoute = node.attributes.properties.some(
          (item) => ts.isJsxAttribute(item) && item.name.getText() === "index",
        );
        const element = jsxAttribute(node, "element");
        const record = { path: indexRoute ? "/" : routePath, component: element, file: rel };
        frontendRoutes.push(record);
        const routeId = `frontend_route:${record.path || "layout"}:${element || "unknown"}`;
        addNode({ id: routeId, type: "frontend_route", ...record });
        edges.push({ from: fileId, to: routeId, type: "DEFINES" });
      }
    }

    ts.forEachChild(node, visit);
    if (pushed) currentSymbols.pop();
  }

  try {
    visit(sourceFile);
  } catch (error) {
    errors.push({ file: rel, error: String(error) });
  }
}

process.stdout.write(JSON.stringify({ nodes, edges, symbols, frontend_routes: frontendRoutes, api_requests: apiRequests, errors }, null, 2));
