"""Materialize the published repository layout without replacing existing files."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote


ASSETS = Path(__file__).resolve().parents[1] / "assets"
sys.path.insert(0, str(ASSETS / "project/tools"))
from check_harness import prose
from feature_registry import inspect_features, ledger_rows, local_file, read_json, require_capability
from feature_evidence import CURRENT


PREVIOUS = {
    "project/docs/RELEASES.md": {"bf9aa24b61229dab1608e4fc6d1b168decfaa7e57cd1abb7850b295cc5b93708"},
    "project/tools/release_features.py": {"d4a882e20d8a6e47dc3ac3ca329689756b5b8f7a0a06ecea363fa6237668eeae"},
    "project/tools/feature_evidence.py": {"afadb6b11e92ad1e582d3d8bc317021c0b40ac6ca19ab74817061e3eb91ea8cd"},
    "project/docs/FEATURES.md": {"babc5b0e8c94dded41474c89ae9e5941f0ed1dd140cd4abefa9d0aee03786d53"},
    "project/tools/feature_registry.py": {"026304b294494ff33ae4de59359a2616b07671f729f0453c89a72be3db2ade62"},
    "project/tools/.gitattributes": {"db21cf20d07b95dce1a86d28c3c7c701d7081b2155f630885c3fbcb762ea44b2",
                                     "f02065e7b23b8e3b356d440d7080902c6836b9c591836c122a0e85379a0d84a5"},
    "project/tools/scan_docs.py": {"144bddd3ee68442ef4ac12102a9627edc949fc2f0337a4276dcd95686d686016"},
    "project/tools/harness-suite.json": {"dfd1066d93f28d8ae4776d16d8f35e7fd52e6e4ffce3c906c3609d510277aec7"},
    "project/tools/check_delivery.py": {"4f59097262a485cfd78d1b6735ec7bdeb69027ab5ed286c04c16d85e8439230a",
                                        "bbae24cf5f72abb9061bd56e415aa8d6422905eb7685d3d546485f024951fe76",
                                        "9dde3a18ab9bd0555ccc7958168f91cf7b6f412d792156f5970ada9c33900d64"},
    "project/tools/check_harness.py": {"c6eca7f29099f271e0b638c8c364faa597c17f1f457e271bf553c34ad8457568",
                                       "581c8676ff3bcebb63b7f8f384bd28b8a6bd200fab3f08737659917aca7376cc"},
    "github-ci.yml": {"4d697cf7fbdbf8225478ac46c73343ffca3b5942c2bd16c3ad1300f1ce8d93b4",
                      "814c7529d94659f21213e245c27b4163949114b8af16898f7253b2bbe77a6cec",
                      "a4dabc45faf400f79c4dffd21579435ed1f21e4405328c0a92e5ce90620ea852",
                      "21eff09ace1656d087dfe0bd2a7d454b90bca40d6e8e7f0f18274324cfbd2dc9",
                      "409d72ef81542e47550fcacf17b6bcb878012d23a4e040125e91b0d1c763e430"},
    "project/AGENTS.md": {"e8cdb5df0e53de02bf39a5242f567a7ec871a1f5310436cd97ced21f52ec0dd0",
                          "4e0d475595c3caf6d66dac442d85d4fcc65b19032bf0a9b68dc1b3b08125ebf8",
                          "5d340288ca72adf5dde3123c8412b28dcd250465405230e53f344f73fb4b1fd9",
                          "2d9c1d1aefcb4e225a373e38da2de9975498f3b20b968c12c130aacc95a72a5f",
                          "7a5e6204200f04738b7e1ff6874b7060ac346619335ecc356367d2cf3b2adb46",
                          "6f6462254990d1c72fafe27c0027a5b666afd0669173ac72c751c4bfc4a15e17",
                          "7eaa7a877be62bc98a5ef30960e7dd260530a321a92a53f83810e01fb86c3d9c"},
    "project/docs/ACCEPTANCE.md": {"cee4381be71655e647dbf4db6d4a09d8a9ae2a051b218848180f624ee7eafd8f",
                                   "cfbf9665aabcc2cfe753e2b9c8f8b6fdd3915f73188a9bdde2972eeeb50f5330",
                                   "c3f94c2cf12aece6df724363304f5255f5575c60af38ec70bbc6c8d016de5519",
                                   "f22282b8f424383085dab600022db2524055ec42aa0d725146430a9bcb8383af",
                                   "3a98ea0ef8cf24cc6beb94a5f977506d9cf3aa1e98e44031a11a916b0696ff4b"},
    "project/tools/verify_behavior.py": {"7a9ee8f8962a7eb03112080f956cf9c9283707d634e787dcdf4be9ce8c6c6e9a",
                                         "5776458647e2a4e12bfd83cb6bd8cdb4fccd4cea44f4834a92e53888b1551ee4",
                                         "8e9fab938e24141e255d9432d496ac2a65a9bbca5d8ed1e29880fc97fdc3496b",
                                         "bf4a21c2cba6477df3991c74ad501c04029d7fb68690625beafcbff602da095f",
                                         "620379bdfdfbe01dd7974ccf5b75d7cac0f65e2a3aa5e2331cac58e331e7eca8",
                                         "da9394e8a92210f3274d825bdfe621a244429a13fb157ebec2726010a0626599",
                                         "d304de31ff680f4c20d7a2e738c8ebe4a544784126be3489e9200ce5f699e9e0",
                                         "1b4d7ff96d149322be4022acd65781dfa33d047ab39a790beb44af103635f5d8"},
    "project/docs/PLANS.md": {"d082f78d610f635673b9936da46d022cf5858fe6462619eb4e99ac44ba2d2922",
                              "e3e1c82c23d59c3230ccaaed7223f8bfe68abbd12774e8fdfbd5d45b6bcd48c3"},
    "project/docs/QUALITY_SCORE.md": {"d6cc4cf13560bf13d6e21ba0ffec736a4a2148138f5dd76d24ada52defc8f5aa",
                                      "6dd884d8ac082022bd083e142cd6706914a5ee3adb1354f83e6044a91ae056c7"},
}


# Recognize the unmodified templates shipped before optional screenshot and retention support.
for path, signature in {
    "project/docs/ACCEPTANCE.md": "23ab571a567bc27a400f753f9c5eac19752abef01d22308959ca84a27cece758",
    "project/docs/ACCEPTANCE_EVIDENCE.md": "27f264d3ca098b5e39b86c7c7ec406c21df74028c1fb3e3356575a11ec4049b7",
    "project/docs/FRONTEND.md": "7e55c7dd3bb6848ca29a20dc892a1bab07e04ad17c86682d0b5d84b0efc00aa7",
    "project/docs/RELEASES.md": "f696092539c52dfa34e5ce76c9413c77ac14c4d891c16ba185b6694b64f5c283",
    "project/tools/check_delivery.py": "f6f904b8960ce1341a1f638a59908fd42086c1e488f6ab73d8c3464812e55cc2",
    "project/tools/delivery_evidence.py": "64662191e0688f3e9965cfe57ea54a81bc9dfb06d7f4d3c67d8c1bbc74a765eb",
    "project/tools/evidence_contract.py": "992d71c5b6665b516d22ab7e386f7886686e35baefc746846cd1f361c6b2bc2a",
    "project/tools/feature_evidence.py": "5fdeab36240167d541cbc7ca7f45e94d8f7519611ecff456c155fc98a384b79a",
    "project/tools/release_features.py": "4068943db3db15f6fe8d62a6ce545bb4fd5d82727f822fdd0b27caba2922234f",
    "project/tools/scan_docs.py": "58492e63e87bc6f7899ae3159073406953ee9681424906a53b03106363d2d830"
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)

# Pre-activation templates are upgraded only when their content still matches.
PREVIOUS.setdefault("project/docs/ACCEPTANCE_EVIDENCE.md", set()).add(
    "77ee4678a677ac38b5fe771d09e478118fb3c2fa4a55bdd6f6896c9ffbba969d")
for path, signature in {
    "github-ci.yml": "4d697cf7fbdbf8225478ac46c73343ffca3b5942c2bd16c3ad1300f1ce8d93b4",
    "project/AGENTS.md": "e8cdb5df0e53de02bf39a5242f567a7ec871a1f5310436cd97ced21f52ec0dd0",
    "project/docs/ACCEPTANCE.md": "cee4381be71655e647dbf4db6d4a09d8a9ae2a051b218848180f624ee7eafd8f",
    "project/docs/FEATURES.md": "8bc087df6ecf81cbd5a66ba0319081bb2e636a3d3a54f3bb9799c51fb80072ca",
    "project/docs/RELEASES.md": "0ed3fc5c1f98ca670e17e35c6b154d807f62fee2ee216a01d608e06088b19796",
    "project/tools/check_delivery.py": "4f59097262a485cfd78d1b6735ec7bdeb69027ab5ed286c04c16d85e8439230a",
    "project/tools/feature_evidence.py": "d548bfd04b4a399235fa61edddb74001347259b6ce6facdabd98d0a574b2ee01",
    "project/tools/feature_registry.py": "2b1f6b74beb849049d40aa7e242fb5615e6249ee0bf8318f3e16e44f9d65ccf8",
    "project/tools/release_features.py": "c3665b3250ddd3eef543a61ea6831b6a4fa1658f35b856e03e8692e30c35021c",
    "project/tools/verify_behavior.py": "7a9ee8f8962a7eb03112080f956cf9c9283707d634e787dcdf4be9ce8c6c6e9a",
    "project/tools/workflow-gates.json": "8c69486b436fe5d3e90dd9dc344e35fb39b1c175f1ae6f36f6b7c68407d439b8",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)

PREVIOUS.setdefault("github-ci.yml", set()).add("944ccaa26dbefafee9b85d1321ad8b3047826815a76c2d81ad675d4b67c84c1d")
PREVIOUS.setdefault("project/AGENTS.md", set()).add("98210a85e4595ee7524aea1a972396639894af2318f98c4aaed882fccfaf6ac1")
PREVIOUS.setdefault("project/docs/ACCEPTANCE.md", set()).add("2f6b70c2b34bbc79d7b3cf736e6452b59ac56932722fb55273b59f9e7e07a5af")
PREVIOUS.setdefault("project/tools/check_delivery.py", set()).add("b9cf9817a9438fcc164e84ae07698a5442a36a2558084bb70f626846ff5a3c7c")
PREVIOUS.setdefault("project/tools/delivery_alignment.py", set()).add("6f84f19e4cfe76bae3541c48063e508c53726a5f2c1c218a21525122723e4229")
PREVIOUS.setdefault("project/tools/delivery_status.py", set()).add("65e1294fe810b48b963bbefa4e456822ef366cead7c1b20c25cd08e7a6db54c7")
PREVIOUS.setdefault("project/tools/verify_behavior.py", set()).add("946e95feaa1688169c6ceb93bcd44d73c11d4b77a6defd1d44af4e606fb819a8")

# Upgrade the uncustomized templates from just before modification evidence was introduced.
for path, signature in {
    "github-ci.yml": "a41a279173e8ef2bd8e9974fbf2389f6181bea4448e3568a36a4452da1d7c57f",
    "project/AGENTS.md": "f3c8acc8fb2f3c2058b4dc39f8f6d5ad7e3fee4650931ec672e4df1d588d137d",
    "project/docs/ACCEPTANCE.md": "2e5bff27006606fbb90927aec087f2022e37562d51feac8592967da403e15700",
    "project/tools/check_delivery.py": "28935a71f611dffbb620bd9a6539a602e4bae13473d315ead1b5435b71ae7f98",
    "project/tools/verify_behavior.py": "68d2dad75063c8e88d3d5d40515fafe041704c4008457c6cfd61a6a93ccc1ddd",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Recognize the last published templates during a non-destructive upgrade.
for path, signature in {
    "github-ci.yml": "bab497f0c1053a722c18e90863386a77581b9e9a9a3b95af27c5ffb0bd8fa646",
    "project/AGENTS.md": "2340dec185602b000e5c97b6bf16948236ad7c371d944f7d7a3a48b4de76f1c1",
    "project/docs/ACCEPTANCE.md": "f75b8368fc0ee34d87c76f0969f4e9f7c7c92813d17e9e66897ecded6ade6685",
    "project/docs/FRONTEND.md": "078781500595a65b2a95e9daf57d480f50c83d5dcf13d399409da22f77edb6a8",
    "project/docs/RELEASES.md": "7b68ca9962b0e27e541a14853024487b86850a29e534e3643fd398232586cfbc",
    "project/tools/active_features.py": "b06001fbb241a0c1f2f6c86f12741a521156aef52b91fbaa749333e7ec2602c2",
    "project/tools/check_delivery.py": "241de1504336be0d592b86694538c6df96f421739b98e31ee94c995b4d144d31",
    "project/tools/entry_observation.py": "2f9efddda6d5b9a1b1d73ecca0aa7e79700dc27b5a3d7a364af39fd61a44bff1",
    "project/tools/feature_evidence.py": "2418738bd675d69148c0a2d877a4437c51fd22473c3f1d59bb8b1d69f2490b8b",
    "project/tools/release_features.py": "388536d41d4d56ad3d4adfcfb12364e393fe319847076af4e0f5e98e4a8ebbf7",
    "project/tools/verify_behavior.py": "f4d83077dd3ff10ee1614f3304535312240ae9b0084c89686b0a44fa75a8fbbf",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Update unmodified templates from the release before per-fix protection.
for path, signature in {
    "project/AGENTS.md": "8010820f1d96fca85baa93cf052ecd7503d97b33f82bf5bb50a923553eb3d670",
    "project/docs/ACCEPTANCE.md": "00918b60bda97f333d257ed2a45c3d49022841a4668fd8d3dd42a2f54e3c8982",
    "project/tools/verify_behavior.py": "5953c5dd7ef522543dfab067f3dcb99e1becad747b95e4f2bdce06fda5901109",
    "project/tools/check_delivery.py": "99407df2ee09e753f52726633301896a1a6729a817eff4dd8a84ae7344d64758",
    "project/tools/delivery_status.py": "f44d83aab3902586509e4395f39c422a560e61f47332646bc6996270f94fba4b"
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Upgrade only unchanged copies of the previous interview policy and entry.
PREVIOUS.setdefault("project/docs/ACCEPTANCE.md", set()).add("d3f42be1ac90d339fd39fbfcfa4f35d0bf66d6f1a8388570aa97b299f06881ce")
PREVIOUS.setdefault("project/tools/grill_me.py", set()).add("5263d84be6addecaa61258fa4d087b1dc4def6efbabbd6e2e21a462bf3685380")

# Upgrade unmodified copies of the per-edit confirmation policy and its paired tools.
PREVIOUS.setdefault("project/AGENTS.md", set()).add("f2d0851053cceb1b06179d4c01a460854555027d52aa80797d15fb801cec43c5")
PREVIOUS.setdefault("project/docs/ACCEPTANCE.md", set()).add("55bbadf75902b978e4d8bd97fc8dabfbcabd94e2a5dfa47e8dec1acf5b524e48")
PREVIOUS.setdefault("project/tools/check_delivery.py", set()).update({
    "859324c04b809b297057999ca9faa71dc37f48072a618853bf052a9a33386ab8",
    "57225817848d964aae6546c2810253e86f29411d9564238e6063b97fbc5e2e41",
})
PREVIOUS.setdefault("project/tools/delivery_evidence.py", set()).add("e41c311061061e6b6cc0899f26b300826a5518f0c4ea69b84e1044c734058ca3")


# Only upgrade templates matching the last installed or repository version.
PREVIOUS.setdefault("project/AGENTS.md", set()).update({
    "fd38e923482344c10d1aa4dd12322ad7bb442506aa9b4e80fe8cff97cfbbc94c",
})
PREVIOUS.setdefault("project/docs/ACCEPTANCE.md", set()).update({
    "7ba365750df6eb484335c4aaf294c2161a8b6b8dbe3611120d5b65a7809275e5",
})
PREVIOUS.setdefault("project/tools/check_delivery.py", set()).update({
    "13dc99bc248b64066b663632d10a5f0f8a594b9d936f1af5155fe9c47adf147c",
    "f3bbf7c2d94d714272199e874f257f37d0a586438d50e91a10f2aedfe5f5b0d1",
})
PREVIOUS.setdefault("project/tools/delivery_alignment.py", set()).update({
    "24e201dfeee03554e020a42ef8fda6a93d98a255ad4caa3765b7ab2dc53a14d1",
    "6f84f19e4cfe76bae3541c48063e508c53726a5f2c1c218a21525122723e4229",
})
PREVIOUS.setdefault("project/tools/grill_me.py", set()).update({
    "3f5f203d9d10a3386c247d2e72c9bc2e81aad3ff46ed25541b66c79b6038de14",
})
PREVIOUS.setdefault("project/tools/verify_behavior.py", set()).update({
    "e175b3bb1341154f12d71a14420a5284145e5316c2a62271e52f945ad7b9eed7",
    "d7460afd621c4dfe8abe479387395afa2683761ed9f31fe935bf4f2412bd4e06",
})
PREVIOUS.setdefault("project/docs/RELEASES.md", set()).add("898b83cb627354115cded2d9dff24cf71930613ab08ef9ba05eb9f543d2554b8")


# Released project files just before docs-review took over the gate checks.
for path, signatures in {
    "github-ci.yml": ('3365bb60a5eba5d2716a6c691af3e2ff91d4f82d604449b9c844f78908b709e1',),
    "project/AGENTS.md": ('dcb8f7137a6820cbb9b5f4387a0f250eb463b9cad7eb35a51146fd2cbe616985',),
    "project/docs/ACCEPTANCE.md": ('a4c79cffcb950633a57073ee9a5f2822d7098a61e3b73929ab22972b9d4594ce',),
    "project/docs/RELEASES.md": ('c60a21f00ba8888a3c98281a460ecfe9bf9e18dc682a3820a85d06122f047f8c',),
    "project/tools/active_features.py": ('8222f05b0967043f515ecbf697faef4a073792e62ddad68c3b266fe3149d9ec5',),
    "project/tools/evidence_contract.py": ('f4fc5212c9f9adbc83ea3308653ddffc56d6c820ee7545aa16f24e05f9a23afb', 'bf572f5e2158a557c512abc20f2964804db50d334ac9c9fa516eb2092d9dfdd0'),
    "project/tools/feature_evidence.py": ('ec302c387e206b15ba297f5e2ec7f2745b68350959f1ea619cdb6ba9be000b35', '389b547c36d38a1484549f23104d63dac1cda8cd14cb899a147d523eb0a6a31e'),
    "project/tools/feature_registry.py": ('23aaec81a5b96e8231868a1e5878fa64d85c8366238296ed3d38fe94a14b6d49',),
    "project/tools/gate_mutations.py": ('f1b3daf50b718d4f96db5e1c1e5733aef53ae86adaa6e0b454b5a10453a80837',),
    "project/tools/release_features.py": ('99d48f12836d0ba6972b562e571cb34c4b73d5bb9597245321866c971728464f', '5cdfe6c01e96253a74235ec4d1c0f51634b2ba04674efdc3559d4d5e08dafb34'),
    "project/tools/verify_behavior.py": ('a5477b54adef9af96cef5863711161cfcb5ccf6120393f2f71fbcfbd9385a1d7',),
}.items():
    PREVIOUS.setdefault(path, set()).update(signatures)


# Versions immediately preceding scenario-level evidence.
for path, signatures in {
    "github-ci.yml": ("793d704b05dd921a569ca20483e49eaaff64802045a7d1bfc3b49dfa44c483a8",),
    "project/docs/ACCEPTANCE_EVIDENCE.md": ("842bdf2ec6ab14660350ad9c3038d0f7cab3647ec4291f2fe88ae5f169df61b5",),
    "project/docs/RELEASES.md": ("ac8e57b7372d869a7e4a211ea183af4e90d83549fd9642efebc043d4b6a92722",),
    "project/tools/active_features.py": ("bdc5f58b1a5760703bf8b164b22814996a2c5c77f9053ab7111a67cfc4e7ae18",),
    "project/tools/delivery_status.py": ("8bdf4754949811110e6e44d4b3cb9999d99565e1b0ecd006001c393551d18647",),
    "project/tools/evidence_work.py": ("518a765611c33e2f1fe0ea82ca7aaec76549f97e798f5c258f813db348c924cb",),
    "project/tools/feature_evidence.py": ("4582b5e71620ebc68cc76a3f0147beca4e47b7ab124e0b91fc50d4cc90dc57aa",),
    "project/tools/feature_registry.py": ("65c00f27be7d26ad59a5f88c9cb68b17b3f07afd686f62a18b6a12efd38c0ee8",),
    "project/tools/gate_mutations.py": ("ad537439bcc4cd15342ccf9b013d2bd502809db45c91e064c477623190cf0190",),
    "project/tools/release_features.py": ("228849ad4e8988349b63a7d81e1220e7066ad0c79bf88ad35738c6f0a8c2e643",),
    "project/tools/review_gates.py": ("5f2c287c5793c6c43f45bc510bc450d28a257e9d54695259def03c3f4a8bde2e",),
    "project/tools/verify_behavior.py": ("31c37af40dc22f59c43ebd2fd42bd63b13ebc1ac39dac2177e88eacf2ecdf86d",),
}.items():
    PREVIOUS.setdefault(path, set()).update(signatures)


# Before delivery memory. Preserve locally edited receipts, commands and navigation.
for path, signature in {
    "project/tools/check_delivery.py": "4a758c90267c73e05f0ea7e69c2318ffc424ebf54961b4ab17486f0488c599f9",
    "project/docs/ACCEPTANCE.md": "303544ef5c58c9c88db96c1411dbc5ef2bc0c94897eddb0ac1fc7ec985173110",
    "project/AGENTS.md": "82b5246132a0972e8d809591a19a97f31561628c6ca0ccc2a6bb00847c3743d5",
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Before optional publication. Upgrade only untouched, known template files.
for path, signature in {
    "github-ci.yml": "15edd3cbbe04dc60c14d562eb1cf2cb64ca6ece2a7a34fb466cc208e7c0744d8",
    "project/AGENTS.md": "66b0e6235a3ea79210246d987ca96011a79bcbb1e4e33e33858140c01cb893d9",
    "project/docs/ACCEPTANCE.md": "0782eb4a5c198eab6af33789dd873f41cabf80fa188ce28af16705268767f9c0",
    "project/docs/RELEASES.md": "8c37c27f20af76b63a55b2d61341b19628d8c0d6f2fb87d307a7063a2c41d398",
    "project/tools/check_delivery.py": "8bfbdbc51c0b51210dd39a81872fd4923f6d900854489cd52fca898591e01692",
    "project/tools/delivery_status.py": "c3d308f185abfdf2153b7e90a5e78fee9b64485ceb97e76f1508ae8b815800a7",
    "project/tools/review_gates.py": "ae58d236d54675601331c16ac6d46af415bad029776bf586c15d75272c2dd90f",
    "project/tools/verify_behavior.py": "876c3feaa8c152c49708c54c2f1daf9fc8f6d06c8c75825448d540c5253318af"
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


# Published templates from main at 1f5eed1. Keep project-edited variants untouched.
for path, signature in {
    "github-ci.yml": "60b20ddfab3d7cfb53118623eb18aa02d33de2915d647528218ba101f0a6a805",
    "project/AGENTS.md": "80aa54c5e83143d6c5ea7a608a026d406b92850ed0b99fd24650bbe248db1a51",
    "project/docs/ACCEPTANCE.md": "9cf9f5fa7e10df68c13c7c70e9f211a2a84371501cd42570c78fa2f264ad788c",
    "project/docs/ACCEPTANCE_EVIDENCE.md": "de8f2eba88e5f7e7b8973684950c4941167a81ef37a5070207c5608acd1393d6",
    "project/docs/RELEASES.md": "6c82cf90b4bde7becdfd8f3cd880d2473b165bc42d7363ea740ad18333368dd3",
    "project/tools/check_delivery.py": "ad2a16c8b0dfe99549768ab4282c4b1219bd1a217c49481968a3a52d8db621fd",
    "project/tools/evidence_contract.py": "ae347739c7b0d80d64789d3841c9e2cb385193a248f6130e884974667790aff1",
    "project/tools/verify_behavior.py": "d3fdbe5eeaf721ab00e5dae4729ca75f35829d7377b07a80a258a4563930d6dc"
}.items():
    PREVIOUS.setdefault(path, set()).add(signature)


def refresh_navigation(existing, template, prior):
    # Only edit our released block. Preserve all surrounding bytes, including BOM and CRLF.
    title = re.escape("## harnessess 项目导航".encode())
    pattern = (rb"(?m)^<!-- harnessess:navigation -->\r?\n" + title
               + rb"\r?\n\r?\n([\s\S]*?)\r?\n<!-- /harnessess:navigation -->(?=\r?$)")
    blocks = list(re.finditer(pattern, existing))
    if len(blocks) != 1:
        return existing
    block = blocks[0]
    header, body = template.replace(b"\r\n", b"\n").split(b"\n", 1)
    original = header + b"\n\n" + block[1].replace(b"\r\n", b"\n") + b"\n"
    if hashlib.sha256(original).hexdigest() not in prior:
        return existing
    newline = b"\r\n" if b"\r\n" in block[0] else b"\n"
    return existing[:block.start(1)] + body.strip().replace(b"\n", newline) + existing[block.end(1):]


def template_files(root, github_ci, upgrade=False, existing_project=None):
    rows = list(_template_files(root, github_ci, upgrade, existing_project))
    # These tools import each other. Keep a working older set together if a local
    # customization prevents its matching dependency from being upgraded.
    related = {Path("tools") / name for name in ("check_delivery.py", "delivery_alignment.py", "delivery_memory.py",
                                                "delivery_evidence.py", "verify_behavior.py", "delivery_status.py", "installation_check.py",
                                                "review_gates.py", "gate_runtime.py", "gate_mutations.py",
                                                "scenario_review.py", "review_storage.py", "evidence_work.py",
                                                "feature_registry.py", "feature_evidence.py", "evidence_contract.py",
                                                "entry_observation.py", "release_features.py", "active_features.py")}
    custom = [str(path) for path, status, _, _ in rows
              if path in related and status == "keep (compare existing)"]
    legacy_verifier = any(path == Path("tools/verify_behavior.py") and existing is not None
                          and b"from review_gates import" not in existing
                          for path, _, _, existing in rows)
    paired = any(path == Path("tools/verify_behavior.py") and existing is not None
                 for path, _, _, existing in rows)
    # A customized previous entry can be the only changed dependency. Do not
    # install the new helper or advertise its commands without the matching CLI.
    delivery_pair = {Path("tools/check_delivery.py"), Path("tools/delivery_memory.py"),
                     Path("tools/delivery_status.py"), Path("tools/installation_check.py")}
    incomplete = any(str(p) in custom for p in delivery_pair) and any(
        path in delivery_pair and status in {"create", "upgrade"} for path, status, _, _ in rows)
    if custom and (incomplete or legacy_verifier or paired and any(
            path in related and status == "upgrade" for path, status, _, _ in rows)):
        affected = related | {Path("AGENTS.md"), Path("docs/ACCEPTANCE.md"), Path("docs/RELEASES.md"),
                              Path("tools/grill_me.py")}
        for path, status, data, existing in rows:
            workflow = path.parent == Path(".github/workflows")
            if ((workflow or path in affected) and status == "upgrade") or (
                    status == "create" and (workflow or (incomplete and path in delivery_pair)
                                             or (paired and path in {Path("tools/review_gates.py"),
                                                                     Path("tools/scenario_review.py"),
                                                                     Path("tools/review_storage.py")})
                                             or path == Path("tools/delivery_memory.py"))):
                status = "keep (merge review tools together with " + ", ".join(custom) + ")"
                data = existing
            yield path, status, data, existing
    else:
        yield from rows


def _template_files(root, github_ci, upgrade, existing_project):
    if existing_project is None:
        existing_project = root.is_dir() and any(item.name not in {".git", ".gitignore", ".gitattributes"}
                                                  for item in root.iterdir())
    template = ASSETS / "project"
    sources = [(p, p.relative_to(template)) for p in sorted(template.rglob("*"))
               if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    if not sources:
        raise ValueError(f"missing workflow templates: {template}")
    legacy_page = root / "docs/FEATURES.md"
    legacy = None
    if legacy_page.is_file() and legacy_page.resolve() == legacy_page and not (root / "tools/feature-catalog.json").exists():
        legacy_bytes = legacy_page.read_bytes()
        text = legacy_bytes.decode("utf-8-sig")
        if "<!-- harness-features -->" in text:
            legacy = ledger_rows(text)
            backup = root / "docs/FEATURES.legacy.md"
            if backup.exists() and backup.read_bytes() != legacy_bytes:
                raise ValueError("existing legacy feature backup differs; preserve both before adopting")
            sources.insert(0, (template / "docs/FEATURES.md", Path("docs/FEATURES.legacy.md")))
    # A configured release-only project opts into the new view on upgrade.
    deployment_page = Path("docs/DEPLOYED_FEATURES.md")
    active_index = Path("tools/active-evidence.json")
    old_release = (legacy_page.read_bytes() if legacy_page.is_file() and legacy_page.resolve() == legacy_page
                   and not (root / deployment_page).exists() and (root / CURRENT).is_file() else None)
    if old_release is not None and not upgrade:
        sources = [(source, relative) for source, relative in sources if relative not in {deployment_page, active_index}]
    migrate_release = upgrade and old_release is not None and b"<!-- harness-current-release -->" in old_release
    plan_index = Path("docs/exec-plans/active/README.md")
    upstream_index = Path("docs/plans/active/README.md")
    if (root / upstream_index.parent).is_dir() and not (root / upstream_index).exists():
        sources.append((template / plan_index, upstream_index))
    if github_ci:
        workflows = Path(".github/workflows")
        legacy_ci = workflows / "project-harness.yml"
        destination = legacy_ci if (root / legacy_ci).is_file() else workflows / "harnessess.yml"
        sources.append((ASSETS / "github-ci.yml", destination))

    # Check every destination before creating any files. Refuse redirected template paths.
    for _, relative in sources:
        path = root / relative
        if path.resolve() != path or (os.path.lexists(path) and not path.is_file()):
            raise ValueError(f"unsafe or conflicting destination: {path}")
        for parent in path.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f"expected directory: {parent}")
            if parent == root:
                break

    for source, relative in sources:
        dest = root / relative
        data = source.read_bytes()
        if relative in (plan_index, upstream_index) and not dest.exists():
            entries = []
            for plan in sorted(dest.parent.rglob("*.md")):
                if plan.name.casefold() == "readme.md" or plan.resolve() != plan or not plan.is_file():
                    continue
                name = plan.relative_to(dest.parent).as_posix()
                label = re.sub(r"[\[\]\r\n]", " ", name)
                entries.append(f"- [{label}]({quote(name)})")
            if entries:
                data += ("\n" + "\n".join(entries) + "\n").encode("utf-8")
        if relative == Path("tools/feature-audit.json") and existing_project and not dest.exists():
            config = json.loads(data)
            config["inventory"] = "pending"
            data = (json.dumps(config, indent=2) + "\n").encode()
        if legacy is not None and relative == Path("tools/feature-catalog.json"):
            for row in legacy.values():
                row.update(entry="", method="", surface="")
            data = (json.dumps(legacy, ensure_ascii=False, indent=2) + "\n").encode()
        if legacy is not None and relative == Path("docs/FEATURES.legacy.md"):
            data = legacy_bytes
        if migrate_release and relative == deployment_page:
            data = old_release
        status = "create"
        existing = dest.read_bytes() if dest.exists() else None
        if existing is not None:
            normalized = existing.replace(b"\r\n", b"\n")
            prior = PREVIOUS.get(source.relative_to(ASSETS).as_posix(), set())
            if normalized == data.replace(b"\r\n", b"\n"):
                status = "keep"
            elif (legacy is not None or migrate_release) and relative == Path("docs/FEATURES.md"):
                status = "upgrade"
            elif upgrade and hashlib.sha256(normalized).hexdigest() in prior:
                status = "upgrade"
            elif upgrade and relative == Path("AGENTS.md"):
                data = refresh_navigation(existing, data, prior)
                status = "upgrade" if data != existing else "keep (compare existing)"
            else:
                status = "keep (compare existing)"
        if relative == Path("AGENTS.md") and existing is not None and status.startswith("keep ("):
            link = "[当前工作流已激活功能清单](docs/FEATURES.md)"
            visible = prose(existing.decode("utf-8-sig"))
            if not re.search(r"\]\(\s*<?(?:\./)?docs/FEATURES\.md>?(?:#[^)]*)?\s*\)", visible):
                newline = b"\r\n" if b"\r\n" in existing else b"\n"
                data = existing + newline + link.encode() + newline
                status = "upgrade"
        yield relative, status, data, existing


def initialize(root, github_ci, upgrade=False):
    expected = {}
    for relative, status, data, existing in template_files(root, github_ci, upgrade):
        dest = root / relative
        if status == "create":
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write(data)
        elif status == "upgrade":
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                pending = Path(tmp.name)
            try:
                pending.write_bytes(data)
                pending.chmod(dest.stat().st_mode)
                if dest.read_bytes() != existing:
                    raise ValueError(f"file changed during upgrade: {dest}")
                os.replace(pending, dest)
            finally:
                pending.unlink(missing_ok=True)
        if status in {"create", "upgrade"}:
            expected[relative.as_posix()] = hashlib.sha256(data).hexdigest()
        print(f"{status}: {relative.as_posix()}")
        if upgrade and status == "keep (compare existing)" and relative == Path("AGENTS.md"):
            print("Merge the development alignment and release-status instructions from the project AGENTS.md "
                  "template into the existing navigation; preserve local collaboration rules.")
        if github_ci and status == "keep (compare existing)" and relative.parent == Path(".github/workflows"):
            print(f"Merge the documentation scan and protection review from {ASSETS / 'github-ci.yml'} into {dest}, "
                  "and report daily status after docs-review. Use the legacy run command alone or the two separate steps.")
    for name, sha in expected.items():
        if hashlib.sha256(local_file(root, name).read_bytes()).hexdigest() != sha:
            raise ValueError(f"installed file differs: {name}")
    if expected:
        print(f"Installation verified: {len(expected)} written files | Runtime: unverified (no live probe)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="target project directory")
    parser.add_argument("--github-ci", action="store_true", help="include a GitHub Actions check")
    parser.add_argument("--upgrade", action="store_true", help="also update matching unmodified released templates")
    args = parser.parse_args()
    try:
        require_capability("project-init")
        initialize(args.root.resolve(), args.github_ci, args.upgrade)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"init: {exc}\n")


if __name__ == "__main__":
    main()
