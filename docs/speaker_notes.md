# Speaker notes v2 — Finding categorisation mistakes with ML

## Slide 1. Project

I've developed a contextual search for off-road motorcycle parts and gear across 35 web shops.

## Slide 2. How the goods got their category

The categorisation was done this way. 42,000 goods got their category directly through manufacturers' part numbers, taken from their catalogs. Here we got less than 1% of mistakes. The other 190,000 goods, which had no part number in the web shop data (or the number was not in the manufacturers' catalogs), got their category from hard-coded rules: a synonym dictionary, phrases, same or similar names. Here we got around 3–5% of mistakes. And of course it is impossible to check them all manually.

## Slide 3. A tool to detect categorisation mistakes

So a tool was needed to detect categorisation mistakes. The model is trained on trustworthy data: goods that got their category from the part number, plus manually checked data. The model predicts the category from the name of the product, its brand and the catalog section of its part number. A product gets a mistake flag if the model gives the current category less than 0.1 and a different category more than 0.5. Flags are grouped by the rule that caused the mistake, so the rule can be fixed.

## Slide 4. Model

The model is a logistic regression on 378 categories, with around 50,000 training examples. It reads the product name in two ways: as whole words and as pieces of 3 to 5 letters. The pieces help with typos, word endings and Latin/Cyrillic spelling. Plus the brand and the catalog section. All of this is turned into numbers with TF-IDF, about 70,000 features. One technical problem: the default solver needed more than 8 GB of memory, so I switched to the "saga" solver.

## Slide 5. 98%

The trustworthy data was split into 80% training data and 20% test data. Here the model predicted the category with 98% accuracy. To avoid data leakage, we split the data by part number, so the same part number never got into both the training and the test set.

## Slide 6. 80% / 14% / 6%

How good is the model at detecting mistakes? In the final run, 100 random flags were checked manually: 80% were real categorisation mistakes in our database, in 14% the model was wrong, and in 6% it was impossible to figure out the correct category.

## Slide 7. Systematic mistakes are easier to detect

The model was more accurate when the mistake was systematic, so one wrong rule caused a batch of 4 or more flags. Here 81% of the flags were real mistakes. When a rule had only 1–3 flags, it was often the model's own mistake on strangely named goods — only 36% of these flags were correct. The first group, A, contains three quarters of all the mistakes found, so it should be checked first. The second group is smaller and less accurate.

## Slide 8. How we got there

The first model was bad: only 27 of 100 flags were real mistakes. The reason was the training data: in many categories all the trustworthy examples came from one brand. For example, all the chains were from Moto-Master, so the model called every DID chain a "cam chain". It learned the brand, not the part. Tuning the model didn't help, so I fixed the data: I labelled about 700 goods from other brands, so the model could see more than one brand in each category. Then I checked all 2,877 flags myself and gave my decisions back to the model as new training data. The products I had checked were not used for the final test. Step by step we went from 27% to 80% of real mistakes.

## Slide 9. Results

In the end we found and confirmed about 1,900 categorisation mistakes in 106 hard-coded rules. Each rule fix cleans hundreds of goods at once. The script now runs after every database build and gives me a list to check.

## Slide 10. Lessons and next steps

What I learned: data is more important than model tuning. Testing must be honest — I split the data by part number. And 98% accuracy doesn't mean 98% correct flags: mistakes are rare, so the model's own errors are more visible among the flags. Next steps: fix the rules and add more training data for OEM parts.

## Slide 11. Thanks

Thank you! I'm happy to answer questions.

*~674 words ≈ 5.2 min*