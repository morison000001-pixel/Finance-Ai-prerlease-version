/*
 * MIT License
 *
 * Copyright (c) 2025 Finance-AI Contributors
 * (Based on Ta4j, Copyright (c) 2017-2025 Ta4j Organization & respective
 * authors)
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy of
 * this software and associated documentation files (the "Software"), to deal in
 * the Software without restriction, including without limitation the rights to
 * use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
 * the Software, and to permit persons to whom the Software is furnished to do so,
 * subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
 * FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 * COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
 * IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
 * CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 */
package ta4jexamples.solana.ml;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Minimal JSON-based XGBoost predictor that supports binary:logistic models
 * produced by the Python pipeline.
 */
final class XGBoostJsonPredictor {

    private final List<TreeNode> trees;
    private final double baseScore;

    private XGBoostJsonPredictor(List<TreeNode> trees, double baseScore) {
        this.trees = trees;
        this.baseScore = baseScore;
    }

    static XGBoostJsonPredictor load(InputStream inputStream) throws IOException {
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(inputStream, StandardCharsets.UTF_8))) {
            JsonObject root = JsonParser.parseReader(reader).getAsJsonObject();
            JsonObject learner = root.getAsJsonObject("learner");
            if (learner == null) {
                throw new IOException("Invalid XGBoost model: missing learner section");
            }
            JsonObject attributes = learner.getAsJsonObject("attributes");
            double baseScore = 0.0;
            if (attributes != null && attributes.has("base_score")) {
                double parsed = Double.parseDouble(attributes.get("base_score").getAsString());
                if (parsed > 0 && parsed < 1) {
                    baseScore = Math.log(parsed / (1.0 - parsed));
                } else {
                    baseScore = parsed;
                }
            }
            if (attributes != null && attributes.has("global_bias")) {
                baseScore += Double.parseDouble(attributes.get("global_bias").getAsString());
            }
            JsonObject gradientBooster = learner.getAsJsonObject("gradient_booster");
            if (gradientBooster == null) {
                throw new IOException("Invalid XGBoost model: missing gradient_booster");
            }
            JsonObject model = gradientBooster.getAsJsonObject("model");
            if (model == null) {
                throw new IOException("Invalid XGBoost model: missing model section");
            }
            JsonArray treesArray = model.getAsJsonArray("trees");
            if (treesArray == null || treesArray.size() == 0) {
                throw new IOException("XGBoost model contains no trees");
            }

            List<TreeNode> trees = new ArrayList<>(treesArray.size());
            for (JsonElement element : treesArray) {
                JsonObject treeObj = element.getAsJsonObject();
                TreeNode rootNode;
                JsonObject structure = treeObj.getAsJsonObject("tree_structure");
                if (structure != null) {
                    rootNode = buildTree(structure, new HashMap<>());
                } else {
                    rootNode = buildTreeFromArrays(treeObj);
                }
                trees.add(rootNode);
            }
            return new XGBoostJsonPredictor(trees, baseScore);
        }
    }

    double predict(float[] features) {
        double sum = baseScore;
        for (TreeNode tree : trees) {
            sum += tree.predict(features);
        }
        return sigmoid(sum);
    }

    private static double sigmoid(double x) {
        return 1.0 / (1.0 + Math.exp(-x));
    }

    private static TreeNode buildTree(JsonObject nodeJson, Map<Integer, TreeNode> registry) throws IOException {
        int nodeId = nodeJson.get("nodeid").getAsInt();
        TreeNode node = registry.computeIfAbsent(nodeId, id -> new TreeNode());
        node.nodeId = nodeId;

        if (nodeJson.has("leaf")) {
            node.leafValue = nodeJson.get("leaf").getAsFloat();
            node.isLeaf = true;
            return node;
        }

        String split = nodeJson.get("split").getAsString();
        node.featureIndex = parseFeatureIndex(split);
        node.splitCondition = nodeJson.get("split_condition").getAsFloat();
        node.yesNodeId = nodeJson.get("yes").getAsInt();
        node.noNodeId = nodeJson.get("no").getAsInt();
        node.missingNodeId = nodeJson.get("missing").getAsInt();

        JsonArray children = nodeJson.getAsJsonArray("children");
        if (children == null || children.size() < 2) {
            throw new IOException("Non-leaf node missing children definitions");
        }
        for (JsonElement childElement : children) {
            JsonObject child = childElement.getAsJsonObject();
            TreeNode childNode = buildTree(child, registry);
            registry.put(childNode.nodeId, childNode);
        }

        node.left = registry.get(node.yesNodeId);
        node.right = registry.get(node.noNodeId);
        node.missing = registry.get(node.missingNodeId);
        return node;
    }

    private static TreeNode buildTreeFromArrays(JsonObject treeObj) throws IOException {
        JsonObject params = treeObj.getAsJsonObject("tree_param");
        if (params == null || !params.has("num_nodes")) {
            throw new IOException("Array-based tree missing parameter metadata");
        }
        int numNodes = params.get("num_nodes").getAsInt();

        float[] splitConditions = toFloatArray(treeObj.getAsJsonArray("split_conditions"), numNodes);
        float[] baseWeights = toFloatArray(treeObj.getAsJsonArray("base_weights"), numNodes);
        int[] splitIndices = toIntArray(treeObj.getAsJsonArray("split_indices"), numNodes);
        int[] leftChildren = toIntArray(treeObj.getAsJsonArray("left_children"), numNodes);
        int[] rightChildren = toIntArray(treeObj.getAsJsonArray("right_children"), numNodes);
        int[] parentNodes = toIntArray(treeObj.getAsJsonArray("parents"), numNodes);
        int[] defaultLeft = toIntArray(treeObj.getAsJsonArray("default_left"), numNodes);

        Map<Integer, TreeNode> nodes = new HashMap<>();
        for (int nodeId = 0; nodeId < numNodes; nodeId++) {
            TreeNode node = nodes.computeIfAbsent(nodeId, id -> new TreeNode());
            node.nodeId = nodeId;
            int left = leftChildren[nodeId];
            int right = rightChildren[nodeId];
            if (left == -1 && right == -1) {
                node.isLeaf = true;
                node.leafValue = baseWeights[nodeId];
            } else {
                node.isLeaf = false;
                node.featureIndex = splitIndices[nodeId];
                node.splitCondition = splitConditions[nodeId];
                node.yesNodeId = left;
                node.noNodeId = right;
                boolean goLeftOnMissing = defaultLeft.length > nodeId && defaultLeft[nodeId] == 1;
                node.missingNodeId = goLeftOnMissing ? left : right;
            }
            int parentId = parentNodes[nodeId];
            if (parentId >= 0) {
                nodes.computeIfAbsent(parentId, id -> new TreeNode());
            }
        }

        for (TreeNode node : nodes.values()) {
            if (!node.isLeaf) {
                node.left = nodes.get(node.yesNodeId);
                node.right = nodes.get(node.noNodeId);
                node.missing = nodes.get(node.missingNodeId);
            }
        }

        return nodes.getOrDefault(0, new TreeNode());
    }

    private static float[] toFloatArray(JsonArray array, int expectedLength) throws IOException {
        if (array == null || array.size() < expectedLength) {
            throw new IOException("Tree structure missing expected float array data");
        }
        float[] result = new float[expectedLength];
        for (int i = 0; i < expectedLength; i++) {
            result[i] = array.get(i).getAsFloat();
        }
        return result;
    }

    private static int[] toIntArray(JsonArray array, int expectedLength) throws IOException {
        if (array == null || array.size() < expectedLength) {
            throw new IOException("Tree structure missing expected int array data");
        }
        int[] result = new int[expectedLength];
        for (int i = 0; i < expectedLength; i++) {
            result[i] = array.get(i).getAsInt();
        }
        return result;
    }

    private static int parseFeatureIndex(String split) throws IOException {
        if (split.startsWith("f")) {
            return Integer.parseInt(split.substring(1));
        }
        throw new IOException("Unsupported feature name format: " + split);
    }

    private static final class TreeNode {
        int nodeId;
        int featureIndex;
        float splitCondition;
        float leafValue;
        int yesNodeId;
        int noNodeId;
        int missingNodeId;
        TreeNode left;
        TreeNode right;
        TreeNode missing;
        boolean isLeaf;

        double predict(float[] features) {
            if (isLeaf) {
                return leafValue;
            }
            float featureValue = featureIndex >= 0 && featureIndex < features.length ? features[featureIndex]
                    : Float.NaN;
            if (Float.isNaN(featureValue)) {
                if (missing != null) {
                    return missing.predict(features);
                }
                return left != null ? left.predict(features) : (right != null ? right.predict(features) : 0.0);
            }
            if (featureValue < splitCondition) {
                return left != null ? left.predict(features) : 0.0;
            }
            return right != null ? right.predict(features) : 0.0;
        }
    }
}
