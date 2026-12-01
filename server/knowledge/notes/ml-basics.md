# Machine Learning Basics

## Types of learning and the ML workflow

Supervised learning learns a mapping from inputs to labelled outputs: regression predicts
numbers (house prices) and classification predicts categories (spam or not). Unsupervised
learning finds structure in unlabelled data: clustering (k-means, DBSCAN), dimensionality
reduction (PCA) and anomaly detection. Reinforcement learning trains an agent to maximise a
reward through trial and error. Self-supervised learning creates labels from the data itself,
such as predicting the next word, and underlies large language models.

A typical workflow: define the problem and the metric, collect and clean data, split it into
train, validation and test sets, engineer features, train a simple baseline, iterate on models
and hyperparameters using the validation set, evaluate once on the held-out test set, then
deploy and monitor for data drift. Data leakage (information from the test set or the future
leaking into training, such as scaling with statistics from the whole dataset) produces
unrealistically good scores.

## Bias-variance trade-off, overfitting and regularisation

Bias is error from overly simple assumptions (underfitting: poor on training and test data).
Variance is error from sensitivity to the training data (overfitting: great on training data,
poor on new data). Increasing model complexity lowers bias and raises variance; the goal is
the best generalisation.

Fixes for overfitting: more data, simpler models, regularisation, early stopping, dropout in
neural networks, data augmentation and cross-validation. L2 regularisation (ridge) adds the sum
of squared weights to the loss and shrinks weights smoothly; L1 (lasso) adds absolute values
and drives some weights to exactly zero, performing feature selection. K-fold cross-validation
trains on k-1 folds and validates on the remaining one, rotating k times, giving a more
reliable estimate than a single split.

## Core algorithms

Linear regression fits a line minimising mean squared error. Logistic regression applies a
sigmoid to a linear combination to output a probability and is trained with log loss
(cross-entropy). k-nearest neighbours predicts from the closest training points and needs
feature scaling. Decision trees split data on features to maximise purity (Gini impurity or
entropy and information gain); they are interpretable but overfit easily. Random forests
average many trees trained on bootstrapped samples and random feature subsets (bagging), which
reduces variance. Gradient boosting (XGBoost, LightGBM) builds trees sequentially, each fixing
the previous errors, and is often the strongest choice for tabular data. Support vector
machines find the maximum-margin boundary and use kernels for non-linear data. Naive Bayes
applies Bayes' theorem assuming independent features and works well for text classification.
K-means assigns points to the nearest of k centroids and updates centroids iteratively.

## Evaluation metrics

For classification, accuracy is misleading on imbalanced data (99 percent accuracy by always
predicting "not fraud"). Precision = TP / (TP + FP): of the predicted positives, how many were
right. Recall = TP / (TP + FN): of the actual positives, how many were found. F1 is the
harmonic mean of precision and recall. Choose by cost: favour recall for cancer screening and
precision for spam filtering. The ROC curve plots true positive rate against false positive
rate across thresholds and AUC summarises it; precision-recall curves are more informative for
rare positives. A confusion matrix shows all four counts.

For regression: MAE (average absolute error, robust to outliers), MSE and RMSE (penalise large
errors) and R squared (share of variance explained). For ranking and retrieval: Recall@k (did
the relevant item appear in the top k) and MRR (mean of 1 / rank of the first relevant result).

## Neural networks and training

A neural network stacks layers of weighted sums followed by non-linear activations (ReLU,
sigmoid, tanh, GELU). Training minimises a loss with gradient descent: backpropagation applies
the chain rule to compute gradients of the loss with respect to every weight, and an optimiser
(SGD with momentum, Adam) updates weights using a learning rate. Mini-batches balance noisy but
fast updates with stable gradients. Too high a learning rate diverges, too low trains slowly.
Vanishing gradients in deep networks are reduced by ReLU, careful initialisation, batch or
layer normalisation and residual connections. Convolutional networks exploit spatial structure
in images; recurrent networks process sequences but struggle with long dependencies.

## Transformers, embeddings and LLMs

Transformers process sequences with self-attention: each token builds a query, key and value,
and attends to every other token with weights from softmax(QK^T / sqrt(d)), capturing long-range
context in parallel. Positional encodings add order information. Large language models are
decoder-only transformers pre-trained to predict the next token, then instruction-tuned and
aligned with human feedback.

An embedding is a dense vector that represents meaning, so similar texts have nearby vectors
measured by cosine similarity. Retrieval-augmented generation (RAG) embeds a knowledge base,
retrieves the chunks most relevant to a query (often combining vector search with keyword
search such as BM25 and fusing the rankings), and puts them into the prompt so the model answers
from grounded sources with citations, reducing hallucinations. Prompt injection is when
untrusted text contains instructions that try to override the system's rules; mitigations
include delimiting untrusted data, instructing the model to treat it as data only, validating
outputs against a schema and limiting what the model can do.

## Feature engineering and data preparation

Handle missing values by dropping, imputing (mean, median, mode, model-based) or adding a
"missing" indicator. Encode categories with one-hot encoding for low cardinality, target or
frequency encoding for high cardinality, and ordinal encoding when there is a natural order.
Scale features (standardisation or min-max) for distance-based and gradient-based models; tree
models do not need it. For imbalanced classes, use class weights, resampling (SMOTE,
undersampling) and threshold tuning, and evaluate with precision, recall and PR-AUC rather than
accuracy.
